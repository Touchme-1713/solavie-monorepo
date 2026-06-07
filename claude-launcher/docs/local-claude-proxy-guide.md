# local-claude-proxy 搭建指南

> 本地代理服务：拦截 Claude CLI ↔ Anthropic API 通信，保存数据，预留异步测试注入机制。
> 多服务商管理：通过命令行切换 API 提供者/模型/密钥。
> Token 用量记录：按服务商独立记录历史用量（速率计算预备）。

---

## 目录结构

```
Projects/local-claude-proxy/
├── proxy.py           # 主服务：代理核心 + 测试控制接口 + 用量记录
├── proxy.sh           # 命令行控制脚本
├── config.yaml        # 配置：端口、服务商定义、模型目录、密钥引用
└── data/              # 运行时数据目录
    ├── sessions/      # 正常请求/响应完整记录
    │   └── 2026-06-07/
    │       ├── req_a1b2.json
    │       └── res_a1b2.json
    ├── tests/         # 测试注入结果
    │   └── 2026-06-07/
    │       └── T001.json
    └── token_log/     # ✨ Token 用量日志（按服务商分目录）
        ├── anthropic/
        │   └── 2026-06-07.jsonl
        ├── openai/
        │   └── 2026-06-07.jsonl
        └── deepseek/
            └── 2026-06-07.jsonl
```

---

## 第一步：环境变量（API 密钥）

密钥存在 ~/.zshrc 或 .env 文件里，不写在项目中喵~

```bash
# ~/.zshrc
export ANTHROPIC_KEY_PROD="sk-ant-xxxxx"      # Anthropic 生产密钥
export ANTHROPIC_KEY_DEV="sk-ant-yyyyy"        # Anthropic 开发密钥
export ANTHROPIC_ACCOUNT_ID="acc-xxxxx"         # Anthropic 组织 ID
export OPENAI_KEY="sk-openai-xxxxx"             # OpenAI 密钥
export DEEPSEEK_KEY="sk-deepseek-xxxxx"         # DeepSeek 密钥
```

> 配置好后执行 `source ~/.zshrc` 让环境变量生效。

---

## 第二步：创建项目目录

```bash
cd ~/Projects
mkdir -p claude-local-proxy/data/{sessions,tests,token_log/{anthropic,openai,deepseek}}
cd claude-local-proxy
```

---

## 第三步：安装依赖

```bash
pip install aiohttp pyyaml
```

---

## 第四步：创建 `config.yaml`

```yaml
# ── 代理网络配置 ──
proxy:
  main_port: 8080           # Claude CLI 连接的主端口
  control_port: 8081        # 测试/管理控制端口

data:
  dir: "./data"             # 数据存储根目录

request_timeout: 120        # 请求超时（秒）

# ── 测试流量标记 Header ──
test_header_key: "X-Proxy-Test"

# ── 当前激活的配置（切换时会自动更新这里） ──
active:
  provider: "anthropic"            # 当前使用的服务商 ID
  model: "claude-sonnet-4-6"       # 当前使用的模型 ID
  key_name: "ANTHROPIC_KEY_PROD"   # 当前使用的密钥（指向环境变量名）

# ── 服务商定义 ──
providers:
  anthropic:
    name: "Anthropic"
    base_url: "https://api.anthropic.com"
    models:
      - id: "claude-opus-4-8"
        label: "Claude Opus 4.8"
      - id: "claude-sonnet-4-6"
        label: "Claude Sonnet 4.6"
      - id: "claude-haiku-4-5-20251001"
        label: "Claude Haiku 4.5"
    keys:
      - name: "ANTHROPIC_KEY_PROD"
        label: "生产密钥"
      - name: "ANTHROPIC_KEY_DEV"
        label: "开发密钥"

  openai:
    name: "OpenAI"
    base_url: "https://api.openai.com/v1"
    models:
      - id: "gpt-4o"
        label: "GPT-4o"
      - id: "gpt-4o-mini"
        label: "GPT-4o Mini"
    keys:
      - name: "OPENAI_KEY"
        label: "默认密钥"

  deepseek:
    name: "DeepSeek"
    base_url: "https://api.deepseek.com"
    models:
      - id: "deepseek-chat"
        label: "DeepSeek V3"
      - id: "deepseek-reasoner"
        label: "DeepSeek R1"
    keys:
      - name: "DEEPSEEK_KEY"
        label: "默认密钥"
```

---

## 第五步：创建 `proxy.py`

```python
#!/usr/bin/env python3
"""
local-claude-proxy: 本地代理服务

架构：
  正常流量: Claude CLI --[ANTHROPIC_BASE_URL]--> proxy.py(:8080) --[HTTPS]--> api.anthropic.com
  测试流量: proxy.sh inject <json> --[控制端口:8081]--> proxy.py --[带标记]--> api.anthropic.com
  配置切换: proxy.sh provider/model/key use <id> --[控制端口:8081]--> 更新 config.yaml

两个通道在代理内部通过 Header 标记隔离，响应不相互回流。
Token 用量在每次响应后按服务商记录到 data/token_log/<provider>/YYYY-MM-DD.jsonl
"""

import asyncio
import json
import os
import signal
import sys
import time
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import yaml

# ── 配置加载 ──────────────────────────────────────────────

CONFIG_PATH = Path(__file__).parent / "config.yaml"
DATA_DIR = None
CONFIG = None


def load_config():
    global CONFIG, DATA_DIR
    with open(CONFIG_PATH) as f:
        CONFIG = yaml.safe_load(f)
    DATA_DIR = Path(CONFIG["data"]["dir"]).resolve()
    (DATA_DIR / "sessions").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "tests").mkdir(parents=True, exist_ok=True)
    # 自动创建所有服务商的 token_log 子目录
    for provider_id in CONFIG.get("providers", {}):
        (DATA_DIR / "token_log" / provider_id).mkdir(parents=True, exist_ok=True)


def save_config():
    """将当前 CONFIG 写回 config.yaml"""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(CONFIG, f, default_flow_style=False, allow_unicode=True)


# ── 获取激活的配置 ──────────────────────────────────────────

def get_active_provider() -> dict:
    """返回当前激活的服务商定义"""
    pid = CONFIG["active"]["provider"]
    return CONFIG["providers"][pid]


def get_active_key_value() -> str:
    """从环境变量读取当前激活的密钥"""
    key_name = CONFIG["active"]["key_name"]
    value = os.environ.get(key_name)
    if not value:
        raise RuntimeError(f"环境变量 {key_name} 未设置，请先 export")
    return value


def build_upstream_url(path: str) -> str:
    """根据当前激活的服务商构建上游 URL"""
    provider = get_active_provider()
    base = provider["base_url"].rstrip("/")
    return base + "/" + path.lstrip("/")


# ── Token 用量记录 ─────────────────────────────────────────

def log_token_usage(provider: str, model: str, key_name: str,
                    input_tokens: int, output_tokens: int,
                    req_id: str):
    """追加一条 Token 用量到 data/token_log/<provider>/YYYY-MM-DD.jsonl"""
    now = datetime.now(timezone.utc)
    log_dir = DATA_DIR / "token_log" / provider
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{now.strftime('%Y-%m-%d')}.jsonl"
    entry = {
        "ts": now.isoformat(),
        "provider": provider,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "key_name": key_name,
        "req_id": req_id,
    }
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ── 数据保存 ──────────────────────────────────────────────

def _save_file(subdir: str, prefix: str, data: dict) -> Path:
    """保存 JSON 到 data/{subdir}/YYYY-MM-DD/{prefix}_{timestamp}.json"""
    now = datetime.now(timezone.utc)
    day_dir = DATA_DIR / subdir / now.strftime("%Y-%m-%d")
    day_dir.mkdir(parents=True, exist_ok=True)
    path = day_dir / f"{prefix}_{now.strftime('%H%M%S%f')}_{uuid.uuid4().hex[:8]}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


# ── 启动状态文件 ─────────────────────────────────────────

PID_FILE = Path("/tmp/claude-proxy.pid")


def write_pid():
    PID_FILE.write_text(str(os.getpid()))


def remove_pid():
    PID_FILE.unlink(missing_ok=True)


# ── 代理核心 ──────────────────────────────────────────────


class ProxyHandler:
    """处理单次请求：记录 → 注入密钥 → 转发 → 保存 → 记录用量 → 返回"""

    def __init__(self, session: aiohttp.ClientSession):
        self.session = session
        self.test_header_key = CONFIG["test_header_key"]

    async def handle(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        # ── 读取请求体 ──
        body = await request.read()
        try:
            body_text = body.decode("utf-8")
        except UnicodeDecodeError:
            body_text = f"<binary: {len(body)} bytes>"

        # ── 判断是否是测试请求 ──
        test_session = request.headers.get(self.test_header_key)

        # ── 生成请求 ID ──
        req_id = uuid.uuid4().hex[:12]

        # ── 构建上游请求 ──
        proxy_path = request.path
        upstream_url = build_upstream_url(proxy_path)

        # 请求头：复制原始请求，注入 API Key，排除 host 和 test header
        api_key = get_active_key_value()
        upstream_headers = {
            k: v for k, v in request.headers.items()
            if k.lower() not in ("host", self.test_header_key.lower())
        }
        # 注入密钥（不同服务商的 header 名不同，这里统一用 x-api-key）
        upstream_headers["x-api-key"] = api_key

        # ── 组装请求记录 ──
        req_record = {
            "type": "request",
            "test_session": test_session,
            "req_id": req_id,
            "time": datetime.now(timezone.utc).isoformat(),
            "method": request.method,
            "path": proxy_path,
            "upstream_url": upstream_url,
            "active_provider": CONFIG["active"]["provider"],
            "active_model": CONFIG["active"]["model"],
            "active_key": CONFIG["active"]["key_name"],
            "headers": dict(request.headers),
            "body": body_text,
        }

        # ── 转发到上游 ──
        t0 = time.time()
        try:
            async with self.session.request(
                request.method,
                upstream_url,
                headers=upstream_headers,
                data=body,
                timeout=aiohttp.ClientTimeout(total=CONFIG["request_timeout"]),
            ) as resp:
                resp_body = await resp.read()
                elapsed = time.time() - t0

                # ── 解析响应体提取用量 ──
                resp_body_str = resp_body.decode("utf-8", errors="replace")
                input_tokens = 0
                output_tokens = 0
                try:
                    resp_data = json.loads(resp_body_str)
                    usage = resp_data.get("usage", {})
                    input_tokens = usage.get("input_tokens", 0)
                    output_tokens = usage.get("output_tokens", 0)
                except (json.JSONDecodeError, AttributeError):
                    pass

                # ── 组装响应记录 ──
                resp_record = {
                    "type": "response",
                    "test_session": test_session,
                    "req_id": req_id,
                    "time": datetime.now(timezone.utc).isoformat(),
                    "status": resp.status,
                    "elapsed_sec": round(elapsed, 3),
                    "usage": {
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                    },
                    "headers": dict(resp.headers),
                    "body": resp_body_str,
                }

                # ── 分流存储 + 用量记录 ──
                provider_id = CONFIG["active"]["provider"]
                model_id = CONFIG["active"]["model"]
                key_name = CONFIG["active"]["key_name"]

                if test_session:
                    # 测试流量 → 写入 tests/
                    _save_file("tests", f"T_{test_session}_req", req_record)
                    test_res_path = _save_file("tests", f"T_{test_session}_res", resp_record)
                    # 也记录测试流量的用量
                    log_token_usage(provider_id, model_id, key_name,
                                    input_tokens, output_tokens, req_id)
                    return aiohttp.web.json_response({
                        "status": "test_completed",
                        "test_session": test_session,
                        "result_file": str(test_res_path),
                        "http_status": resp.status,
                        "usage": {"input": input_tokens, "output": output_tokens},
                    })
                else:
                    # 正常流量 → 写入 sessions/
                    _save_file("sessions", "req", req_record)
                    _save_file("sessions", "res", resp_record)
                    # 记录用量
                    log_token_usage(provider_id, model_id, key_name,
                                    input_tokens, output_tokens, req_id)

                    # 返回原始响应
                    return aiohttp.web.Response(
                        body=resp_body,
                        status=resp.status,
                        headers={k: v for k, v in resp.headers.items()
                                 if k.lower() not in ("transfer-encoding",)},
                    )

        except asyncio.TimeoutError:
            _save_file("sessions" if not test_session else "tests",
                       "err", {"type": "error", "req_id": req_id,
                               "error": "upstream_timeout", "path": proxy_path})
            if test_session:
                return aiohttp.web.json_response({"status": "test_error",
                                                  "error": "upstream_timeout"}, status=504)
            return aiohttp.web.Response(body=b"Upstream timeout", status=504)

        except Exception as e:
            _save_file("sessions" if not test_session else "tests",
                       "err", {"type": "error", "req_id": req_id,
                               "error": str(e), "path": proxy_path})
            if test_session:
                return aiohttp.web.json_response({"status": "test_error", "error": str(e)}, status=502)
            return aiohttp.web.Response(body=f"Proxy error: {e}".encode(), status=502)


# ── 控制接口（端口 8081） ──────────────────────────────────


async def cmd_status(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """GET /status — 查询代理运行状态"""
    data_dir = str(DATA_DIR)
    session_count = sum(1 for _ in (DATA_DIR / "sessions").rglob("req_*.json"))
    test_count = sum(1 for _ in (DATA_DIR / "tests").rglob("*req*.json"))
    active = CONFIG["active"]

    # 收集各服务商今日用量
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    token_summary = {}
    for pid in CONFIG.get("providers", {}):
        log_path = DATA_DIR / "token_log" / pid / f"{today}.jsonl"
        inp = out = 0
        if log_path.exists():
            for line in log_path.read_text().strip().split("\n"):
                if line:
                    entry = json.loads(line)
                    inp += entry.get("input_tokens", 0)
                    out += entry.get("output_tokens", 0)
        token_summary[pid] = {"input_tokens": inp, "output_tokens": out}

    return aiohttp.web.json_response({
        "status": "running",
        "pid": os.getpid(),
        "main_port": CONFIG["proxy"]["main_port"],
        "control_port": CONFIG["proxy"]["control_port"],
        "active": {
            "provider": active["provider"],
            "model": active["model"],
            "key_name": active["key_name"],
        },
        "data_dir": data_dir,
        "stats": {
            "session_requests": session_count,
            "test_requests": test_count,
        },
        "token_usage_today": token_summary,
    })


async def cmd_list(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """GET /list/{resource} — 列出可用资源

    GET /list/providers  → 所有服务商
    GET /list/models     → 当前服务商的模型
    GET /list/keys       → 当前服务商的密钥
    """
    resource = request.match_info.get("resource")
    active = CONFIG["active"]
    provider_id = active["provider"]
    provider = CONFIG["providers"][provider_id]

    if resource == "providers":
        return aiohttp.web.json_response({
            "providers": [
                {"id": pid, "name": p["name"]}
                for pid, p in CONFIG["providers"].items()
            ],
            "active": provider_id,
        })
    elif resource == "models":
        return aiohttp.web.json_response({
            "provider": provider_id,
            "models": provider["models"],
            "active": active["model"],
        })
    elif resource == "keys":
        return aiohttp.web.json_response({
            "provider": provider_id,
            "keys": provider["keys"],
            "active": active["key_name"],
        })
    return aiohttp.web.json_response({"error": f"unknown resource: {resource}"}, status=400)


async def cmd_use(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """POST /use/{resource}/{id} — 切换配置

    POST /use/provider/anthropic
    POST /use/model/claude-opus-4-8
    POST /use/key/ANTHROPIC_KEY_PROD
    """
    resource = request.match_info.get("resource")
    resource_id = request.match_info.get("id")
    active = CONFIG["active"]

    if resource == "provider":
        if resource_id not in CONFIG["providers"]:
            return aiohttp.web.json_response({"error": f"未知服务商: {resource_id}"}, status=400)
        # 切换到新服务商，重置 model 和 key 为该服务商的第一个
        provider = CONFIG["providers"][resource_id]
        CONFIG["active"]["provider"] = resource_id
        CONFIG["active"]["model"] = provider["models"][0]["id"]
        CONFIG["active"]["key_name"] = provider["keys"][0]["name"]
        save_config()
        return aiohttp.web.json_response({"status": "switched", "active": CONFIG["active"]})

    elif resource == "model":
        provider = CONFIG["providers"][active["provider"]]
        model_ids = [m["id"] for m in provider["models"]]
        if resource_id not in model_ids:
            return aiohttp.web.json_response({"error": f"当前服务商无此模型: {resource_id}"}, status=400)
        CONFIG["active"]["model"] = resource_id
        save_config()
        return aiohttp.web.json_response({"status": "switched", "active": CONFIG["active"]})

    elif resource == "key":
        provider = CONFIG["providers"][active["provider"]]
        key_names = [k["name"] for k in provider["keys"]]
        if resource_id not in key_names:
            return aiohttp.web.json_response({"error": f"当前服务商无此密钥: {resource_id}"}, status=400)
        CONFIG["active"]["key_name"] = resource_id
        save_config()
        return aiohttp.web.json_response({"status": "switched", "active": CONFIG["active"]})

    return aiohttp.web.json_response({"error": f"unknown resource: {resource}"}, status=400)


async def cmd_token(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """GET /token/{provider} — 查 Token 用量

    GET /token/anthropic         → 今天 Anthropic 用量明细
    GET /token/anthropic?days=7  → 近 7 天
    """
    provider = request.match_info.get("provider")
    if provider not in CONFIG.get("providers", {}):
        return aiohttp.web.json_response({"error": f"未知服务商: {provider}"}, status=400)

    days = int(request.query.get("days", 1))

    log_dir = DATA_DIR / "token_log" / provider
    if not log_dir.exists():
        return aiohttp.web.json_response({"provider": provider, "entries": [], "total": {}})

    today = datetime.now(timezone.utc)
    entries = []
    totals = {"input_tokens": 0, "output_tokens": 0}
    for i in range(days):
        date_str = today.strftime("%Y-%m-%d") if i == 0 else (
            today - __import__("datetime").timedelta(days=i)).strftime("%Y-%m-%d")
        log_path = log_dir / f"{date_str}.jsonl"
        if log_path.exists():
            for line in log_path.read_text().strip().split("\n"):
                if line:
                    entry = json.loads(line)
                    entries.append(entry)
                    totals["input_tokens"] += entry.get("input_tokens", 0)
                    totals["output_tokens"] += entry.get("output_tokens", 0)

    return aiohttp.web.json_response({
        "provider": provider,
        "days": days,
        "total": totals,
        "entries": entries,
    })


async def cmd_inject(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """
    POST /inject — 注入测试请求

    请求体 JSON：
    {
        "path": "/v1/messages",
        "method": "POST",
        "headers": {"anthropic-version": "2023-06-01"},
        "body": { ... },
        "test_id": "T001"
    }
    """
    try:
        payload = await request.json()
    except json.JSONDecodeError:
        return aiohttp.web.json_response({"error": "invalid_json"}, status=400)

    test_session = payload.get("test_id", uuid.uuid4().hex[:8])
    target_path = payload.get("path", "/v1/messages")
    method = payload.get("method", "POST").upper()
    body = payload.get("body", {})
    extra_headers = payload.get("headers", {})

    # 发往主端口，带测试标记
    target_url = f"http://127.0.0.1:{CONFIG['proxy']['main_port']}{target_path}"
    headers = {CONFIG["test_header_key"]: test_session, **extra_headers}

    try:
        async with aiohttp.ClientSession() as sess:
            async with sess.request(method, target_url, json=body, headers=headers) as resp:
                result = await resp.json()
                return aiohttp.web.json_response({
                    "test_session": test_session,
                    "status": "injected",
                    "proxy_response": result,
                })
    except Exception as e:
        return aiohttp.web.json_response({
            "test_session": test_session,
            "status": "injection_failed",
            "error": str(e),
        }, status=502)


# ── 服务器启动 ──────────────────────────────────────────


def create_app() -> aiohttp.web.Application:
    app = aiohttp.web.Application()

    async def proxy_route(request):
        handler = ProxyHandler(app["client_session"])
        return await handler.handle(request)

    app.router.add_route("*", "/{tail:.*}", proxy_route)
    return app


def create_control_app() -> aiohttp.web.Application:
    app = aiohttp.web.Application()
    app.router.add_get("/status", cmd_status)
    app.router.add_get("/list/{resource}", cmd_list)
    app.router.add_post("/use/{resource}/{id}", cmd_use)
    app.router.add_get("/token/{provider}", cmd_token)
    app.router.add_post("/inject", cmd_inject)
    return app


async def main():
    load_config()
    write_pid()

    connector = aiohttp.TCPConnector(limit=100)

    # 主代理
    proxy_app = create_app()
    async def on_startup(app):
        app["client_session"] = aiohttp.ClientSession(connector=connector)
    async def on_cleanup(app):
        await app["client_session"].close()
    proxy_app.on_startup.append(on_startup)
    proxy_app.on_cleanup.append(on_cleanup)

    # 控制服务
    control_app = create_control_app()

    runner_p = aiohttp.web.AppRunner(proxy_app)
    runner_c = aiohttp.web.AppRunner(control_app)
    await runner_p.setup()
    await runner_c.setup()

    site_p = aiohttp.web.TCPSite(runner_p, "127.0.0.1", CONFIG["proxy"]["main_port"])
    site_c = aiohttp.web.TCPSite(runner_c, "127.0.0.1", CONFIG["proxy"]["control_port"])
    await site_p.start()
    await site_c.start()

    print(f"[proxy] 主代理 → http://127.0.0.1:{CONFIG['proxy']['main_port']}")
    print(f"[proxy] 控制接口 → http://127.0.0.1:{CONFIG['proxy']['control_port']}")
    print(f"[proxy] 当前提供者: {CONFIG['active']['provider']}")
    print(f"[proxy] 当前模型: {CONFIG['active']['model']}")
    print(f"[proxy] 当前密钥: {CONFIG['active']['key_name']}")
    print(f"[proxy] 数据目录: {DATA_DIR}")
    print(f"[proxy] PID: {os.getpid()}")
    print("[proxy] 已就绪喵~ (=^･ω･^=)")

    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        remove_pid()
        print("\n[proxy] 已停止")
```

---

## 第六步：创建 `proxy.sh`

```bash
#!/usr/bin/env bash
# local-claude-proxy 控制脚本
set -e

PROXY_DIR="$(cd "$(dirname "$0")" && pwd)"
PID_FILE="/tmp/claude-proxy.pid"
CONTROL_PORT=8081

case "${1:-help}" in
    start)
        if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
            echo "[proxy] 已在运行中 PID=$(cat "$PID_FILE")"
            exit 1
        fi
        cd "$PROXY_DIR"
        nohup python3 proxy.py > proxy.log 2>&1 &
        echo "[proxy] 启动中 PID=$! ..."
        sleep 1
        if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
            echo "[proxy] 已启动 PID=$(cat "$PID_FILE")"
        else
            echo "[proxy] 启动失败，查看 proxy.log"
        fi
        ;;

    stop)
        if [[ ! -f "$PID_FILE" ]]; then
            echo "[proxy] 未在运行"
            exit 0
        fi
        kill "$(cat "$PID_FILE")" 2>/dev/null || true
        rm -f "$PID_FILE"
        echo "[proxy] 已停止"
        ;;

    status)
        if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
            echo "[proxy] 运行中 PID=$(cat "$PID_FILE")"
            curl -s "http://127.0.0.1:$CONTROL_PORT/status" | python3 -m json.tool
        else
            echo "[proxy] 未运行"
        fi
        ;;

    provider)
        case "$2" in
            list)
                curl -s "http://127.0.0.1:$CONTROL_PORT/list/providers" | python3 -m json.tool
                ;;
            use)
                if [[ -z "$3" ]]; then echo "用法: $0 provider use <id>"; exit 1; fi
                curl -s -X POST "http://127.0.0.1:$CONTROL_PORT/use/provider/$3" | python3 -m json.tool
                ;;
            *)  echo "用法: $0 provider {list|use <id>}" ;;
        esac
        ;;

    model)
        case "$2" in
            list)
                curl -s "http://127.0.0.1:$CONTROL_PORT/list/models" | python3 -m json.tool
                ;;
            use)
                if [[ -z "$3" ]]; then echo "用法: $0 model use <id>"; exit 1; fi
                curl -s -X POST "http://127.0.0.1:$CONTROL_PORT/use/model/$3" | python3 -m json.tool
                ;;
            *)  echo "用法: $0 model {list|use <id>}" ;;
        esac
        ;;

    key)
        case "$2" in
            list)
                curl -s "http://127.0.0.1:$CONTROL_PORT/list/keys" | python3 -m json.tool
                ;;
            use)
                if [[ -z "$3" ]]; then echo "用法: $0 key use <name>"; exit 1; fi
                curl -s -X POST "http://127.0.0.1:$CONTROL_PORT/use/key/$3" | python3 -m json.tool
                ;;
            *)  echo "用法: $0 key {list|use <name>}" ;;
        esac
        ;;

    token)
        case "$2" in
            summary)
                curl -s "http://127.0.0.1:$CONTROL_PORT/status" | python3 -c "
import json,sys
data = json.load(sys.stdin)
print('今日 Token 用量：')
for pid, usage in data.get('token_usage_today', {}).items():
    print(f'  {pid}: input={usage[\"input_tokens\"]}, output={usage[\"output_tokens\"]}')
"
                ;;
            log)
                if [[ -z "$3" ]]; then echo "用法: $0 token log <provider> [days]"; exit 1; fi
                days="${4:-1}"
                curl -s "http://127.0.0.1:$CONTROL_PORT/token/$3?days=$days" | python3 -m json.tool
                ;;
            *)  echo "用法: $0 token {summary|log <provider> [days]}" ;;
        esac
        ;;

    inject)
        if [[ ! -f "$2" ]]; then
            echo "用法: $0 inject <请求体JSON文件> [test_id]"
            exit 1
        fi
        test_id="${3:-T$(date +%s)}"
        payload=$(cat "$2" | python3 -c "
import json,sys
d=json.load(sys.stdin)
d['test_id']='$test_id'
print(json.dumps(d))
")
        curl -s -X POST "http://127.0.0.1:$CONTROL_PORT/inject" \
            -H "Content-Type: application/json" \
            -d "$payload" | python3 -m json.tool
        ;;

    *)
        echo "用法: $0 {start|stop|status|provider|model|key|token|inject}"
        echo ""
        echo "  配置管理:"
        echo "    provider list                 列出所有服务商"
        echo "    provider use <id>             切换到指定服务商"
        echo "    model list                    列出当前服务商的模型"
        echo "    model use <id>                切换模型"
        echo "    key list                      列出当前服务商的密钥"
        echo "    key use <name>                切换密钥"
        echo ""
        echo "  Token 用量:"
        echo "    token summary                 查看今日用量汇总"
        echo "    token log <provider> [days]   查看明细记录"
        echo ""
        echo "  其他:"
        echo "    inject <json_file> [test_id]  注入测试请求"
        ;;
esac
```

```bash
chmod +x proxy.sh
```

---

## 使用方式

### 前置准备：确保环境变量已设置

```bash
echo $ANTHROPIC_KEY_PROD  # 确认有值
```

### 启动代理

```bash
cd ~/Projects/claude-local-proxy
./proxy.sh start
```

### 配置 Claude CLI 走代理

```bash
export ANTHROPIC_BASE_URL="http://127.0.0.1:8080"
claude ...   # 正常使用
```

### 查看状态

```bash
./proxy.sh status
```

返回示例：
```json
{
  "status": "running",
  "active": {
    "provider": "anthropic",
    "model": "claude-sonnet-4-6",
    "key_name": "ANTHROPIC_KEY_PROD"
  },
  "token_usage_today": {
    "anthropic": {"input_tokens": 1520, "output_tokens": 890},
    "openai": {"input_tokens": 0, "output_tokens": 0}
  }
}
```

### 切换配置

```bash
# 切换服务商（自动切到该服务商的第一个模型和密钥）
./proxy.sh provider use openai

# 同一个服务商内切换模型
./proxy.sh model use gpt-4o-mini

# 切换密钥
./proxy.sh key use ANTHROPIC_KEY_DEV
```

### 查 Token 用量

```bash
# 查看各服务商今日汇总
./proxy.sh token summary

# 查看 specific 服务商的明细
./proxy.sh token log anthropic
./proxy.sh token log anthropic 7    # 近7天
```

### 注入测试

```bash
# 准备 test_payload.json
# 然后执行
./proxy.sh inject test_payload.json my_test_001
```

---

## 完整架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│                     local-claude-proxy                               │
│                                                                     │
│  8080 ─── 主端口（代理转发 + 密钥注入 + 用量记录）                    │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ 请求进入 → 检查 X-Proxy-Test Header                           │  │
│  │            ├── 无标记 → 正常流量 → 注入密钥 → 转发 → 响应回CLI │  │
│  │            │                     ↓                             │  │
│  │            │               记录用量 → data/token_log/          │  │
│  │            │                                                   │  │
│  │            └── 有标记 → 测试流量 → 注入密钥 → 转发 → 存tests/ │  │
│  │                                 ↓                              │  │
│  │                           记录用量 → data/token_log/           │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  8081 ─── 控制端口（管理接口）                                         │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ GET  /status              → 状态 + 今日用量                     │  │
│  │ GET  /list/providers      → 列出所有服务商                      │  │
│  │ GET  /list/models         → 列出当前服务商模型                   │  │
│  │ GET  /list/keys            → 列出当前服务商密钥                   │  │
│  │ POST /use/provider/{id}   → 切换服务商                          │  │
│  │ POST /use/model/{id}      → 切换模型                            │  │
│  │ POST /use/key/{name}      → 切换密钥                            │  │
│  │ GET  /token/{provider}    → 查 Token 用量明细                    │  │
│  │ POST /inject              → 注入测试请求                         │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  数据目录                                                            │
│  ├── sessions/        ← 正常流量完整请求/响应                         │
│  ├── tests/           ← 测试流量结果（不回流到 CLI）                  │
│  └── token_log/       ← Token 用量（按服务商/日期分文件）             │
│      ├── anthropic/2026-06-07.jsonl                                  │
│      ├── openai/2026-06-07.jsonl                                     │
│      └── deepseek/2026-06-07.jsonl                                   │
└─────────────────────────────────────────────────────────────────────┘

环境变量（~/.zshrc）        config.yaml（定义结构）        运行时切换
─────────────────           ──────────────────           ─────────────
ANTHROPIC_KEY_PROD  ────▶   providers:                    proxy.sh provider use
ANTHROPIC_KEY_DEV   ────▶     anthropic:                  proxy.sh model use
OPENAI_KEY          ────▶       models: [...]             proxy.sh key use
DEEPSEEK_KEY        ────▶       keys: [...]
```

---

## 自检清单

- [ ] 环境变量：`export ANTHROPIC_KEY_PROD=...` 等已在 ~/.zshrc 中
- [ ] `mkdir -p ~/Projects/claude-local-proxy/data/{sessions,tests,token_log/{anthropic,openai,deepseek}}`
- [ ] `pip install aiohttp pyyaml`
- [ ] `config.yaml` 创建完成
- [ ] `proxy.py` 创建完成
- [ ] `proxy.sh` 创建完成 & `chmod +x`
- [ ] `./proxy.sh start` 启动成功
- [ ] `./proxy.sh status` → 显示运行状态 + 活跃配置
- [ ] `./proxy.sh provider list` → 列出所有服务商
- [ ] `./proxy.sh model list` → 列出当前模型
- [ ] `./proxy.sh key list` → 列出当前密钥
- [ ] `export ANTHROPIC_BASE_URL=http://127.0.0.1:8080` 后 `claude` 正常使用
- [ ] 检查 `data/sessions/` 下有请求记录
- [ ] 检查 `data/token_log/anthropic/` 下有 JSONL 记录
- [ ] `./proxy.sh token summary` → 显示用量
- [ ] `./proxy.sh inject test_payload.json demo01` → 测试注入成功
- [ ] `./proxy.sh provider use openai` → 切换后状态更新
- [ ] `./proxy.sh model use gpt-4o` → 模型切换
- [ ] `./proxy.sh key use ANTHROPIC_KEY_DEV` → 密钥切换
