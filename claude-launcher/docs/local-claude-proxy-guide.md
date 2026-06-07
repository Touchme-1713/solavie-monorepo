# local-claude-proxy 搭建指南

> 本地代理服务：拦截 Claude CLI ↔ Anthropic API 通信，保存数据，预留异步测试注入机制。

## 目录结构

```
Projects/local-claude-proxy/
├── proxy.py           # 主服务：代理核心 + 测试控制接口
├── proxy.sh           # 命令行控制脚本
├── config.yaml        # 配置
└── data/              # 运行时数据目录
    ├── sessions/      # 正常请求记录
    │   └── 2026-06-07/
    │       ├── 103000_req.json
    │       └── 103000_res.json
    └── tests/         # 测试请求结果
        └── 2026-06-07/
            └── T001.json
```

---

## 第一步：创建项目目录

在 pane 2 执行：

```bash
cd ~/Projects
mkdir -p claude-local-proxy/data/{sessions,tests}
cd claude-local-proxy
```

---

## 第二步：安装依赖

```bash
pip install aiohttp pyyaml
```

---

## 第三步：创建 `config.yaml`

```yaml
# 代理配置
proxy:
  main_port: 8080           # Claude CLI 连接的主端口
  control_port: 8081        # 测试控制端口
  target: "https://api.anthropic.com"  # 上游 API

data:
  dir: "./data"             # 数据存储目录

request_timeout: 120        # 请求超时（秒）

# Headers 标记，用于区分正常流量和测试流量
test_header_key: "X-Proxy-Test"
```

---

## 第四步：创建 `proxy.py`

```python
#!/usr/bin/env python3
"""
local-claude-proxy: 本地代理服务

架构：
  正常流量: Claude CLI --[ANTHROPIC_BASE_URL]--> proxy.py(:8080) --[HTTPS]--> api.anthropic.com
  测试流量: proxy test inject --[控制端口:8081]--> proxy.py --[带标记]--> api.anthropic.com

两个通道在代理内部通过 Header 标记隔离，响应不相互回流。
"""

import asyncio
import json
import os
import signal
import sys
import time
import uuid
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


# ── 数据保存 ──────────────────────────────────────────────


def _save_file(subdir: str, prefix: str, data: dict):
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
    """处理单次请求：记录 → 判断标记 → 转发 → 保存响应 → 返回"""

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

        # ── 组装请求记录 ──
        req_record = {
            "type": "request",
            "test_session": test_session,
            "time": datetime.now(timezone.utc).isoformat(),
            "method": request.method,
            "path": request.path,
            "query": str(request.query),
            "headers": dict(request.headers),
            "body": body_text,
        }

        # ── 构建上游请求 ──
        target = CONFIG["proxy"]["target"].rstrip("/") + request.path
        if request.query_string:
            target += "?" + request.query_string

        # 复制请求头，排除 host 和 test header
        upstream_headers = {
            k: v for k, v in request.headers.items()
            if k.lower() not in ("host", self.test_header_key.lower())
        }

        # ── 转发到上游 ──
        t0 = time.time()
        try:
            async with self.session.request(
                request.method,
                target,
                headers=upstream_headers,
                data=body,
                timeout=aiohttp.ClientTimeout(total=CONFIG["request_timeout"]),
            ) as resp:
                resp_body = await resp.read()
                elapsed = time.time() - t0

                # ── 组装响应记录 ──
                resp_record = {
                    "type": "response",
                    "test_session": test_session,
                    "time": datetime.now(timezone.utc).isoformat(),
                    "status": resp.status,
                    "elapsed_sec": round(elapsed, 3),
                    "headers": dict(resp.headers),
                    "body": resp_body.decode("utf-8", errors="replace"),
                    "corresponding_request_path": str(request.path),
                }

                # ── 分流存储 ──
                if test_session:
                    # 测试流量 → 写入 tests/
                    _save_file("tests", f"T_{test_session}_req", req_record)
                    test_res_path = _save_file("tests", f"T_{test_session}_res", resp_record)
                    # 测试响应不返回给 CLI，直接返回 OK
                    return aiohttp.web.json_response({
                        "status": "test_completed",
                        "test_session": test_session,
                        "result_file": str(test_res_path),
                        "http_status": resp.status,
                    })
                else:
                    # 正常流量 → 写入 sessions/
                    _save_file("sessions", "req", req_record)
                    _save_file("sessions", "res", resp_record)

                    # 返回原始响应
                    return aiohttp.web.Response(
                        body=resp_body,
                        status=resp.status,
                        headers={k: v for k, v in resp.headers.items()
                                 if k.lower() not in ("transfer-encoding",)},
                    )

        except asyncio.TimeoutError:
            error_record = {
                "type": "error",
                "test_session": test_session,
                "time": datetime.now(timezone.utc).isoformat(),
                "error": "upstream_timeout",
                "path": request.path,
            }
            if test_session:
                _save_file("tests", f"T_{test_session}_err", error_record)
                return aiohttp.web.json_response({
                    "status": "test_error",
                    "error": "upstream_timeout",
                    "test_session": test_session,
                }, status=504)
            else:
                _save_file("sessions", "err", error_record)
                return aiohttp.web.Response(body=b"Upstream timeout", status=504)

        except Exception as e:
            error_record = {
                "type": "error",
                "test_session": test_session,
                "time": datetime.now(timezone.utc).isoformat(),
                "error": str(e),
                "path": request.path,
            }
            save_dir = "tests" if test_session else "sessions"
            _save_file(save_dir, "err", error_record)
            return aiohttp.web.Response(body=f"Proxy error: {e}".encode(), status=502)


# ── 控制接口（端口 8081） ──────────────────────────────


async def cmd_status(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """GET /status — 查询代理运行状态"""
    data_dir = str(DATA_DIR)
    session_count = sum(1 for _ in (DATA_DIR / "sessions").rglob("req_*.json"))
    test_count = sum(1 for _ in (DATA_DIR / "tests").rglob("*req*.json"))
    return aiohttp.web.json_response({
        "status": "running",
        "main_port": CONFIG["proxy"]["main_port"],
        "control_port": CONFIG["proxy"]["control_port"],
        "target": CONFIG["proxy"]["target"],
        "data_dir": data_dir,
        "stats": {
            "session_requests": session_count,
            "test_requests": test_count,
        },
    })


async def cmd_inject(request: aiohttp.web.Request) -> aiohttp.web.Response:
    """
    POST /inject — 注入测试请求

    请求体 JSON：
    {
        "path": "/v1/messages",           # 目标路径
        "method": "POST",                 # HTTP 方法
        "headers": {"x-api-key": "..."},  # 额外请求头
        "body": { ... },                  # 请求体内容（将填充到请求中）
        "test_id": "T001"                 # 可选自定义测试 ID
    }

    注意：body 中不需要包含 test_header_key，代理会自动注入。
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

    # 构造注入请求（发往主端口，带测试标记）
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

    # 主代理端口：将所有请求转发到上游
    proxy_handler = ProxyHandler(None)  # session 在启动时绑定

    async def proxy_route(request):
        return await proxy_handler.handle(request)

    # 注册所有路径到代理处理
    app.router.add_route("*", "/{tail:.*}", proxy_route)

    return app


def create_control_app() -> aiohttp.web.Application:
    app = aiohttp.web.Application()
    app.router.add_get("/status", cmd_status)
    app.router.add_post("/inject", cmd_inject)
    return app


async def start_proxy(app):
    """启动时初始化"""
    # 创建共享 session
    app["client_session"] = aiohttp.ClientSession()
    # 注入到 handler
    for route in app.router.routes():
        if hasattr(route, "handler") and route.handler.__name__ == "proxy_route":
            break


async def cleanup(app):
    await app["client_session"].close()


async def main():
    load_config()
    write_pid()

    # 主代理服务
    proxy_app = create_app()
    # 修正：把 session 挂到 app 上
    connector = aiohttp.TCPConnector(limit=100)

    async def on_startup(app):
        app["client_session"] = aiohttp.ClientSession(connector=connector)

    async def on_cleanup(app):
        await app["client_session"].close()

    proxy_app.on_startup.append(on_startup)
    proxy_app.on_cleanup.append(on_cleanup)

    # 控制服务
    control_app = create_control_app()

    # 并行启动
    runner_proxy = aiohttp.web.AppRunner(proxy_app)
    runner_control = aiohttp.web.AppRunner(control_app)

    await runner_proxy.setup()
    await runner_control.setup()

    site_proxy = aiohttp.web.TCPSite(runner_proxy, "127.0.0.1", CONFIG["proxy"]["main_port"])
    site_control = aiohttp.web.TCPSite(runner_control, "127.0.0.1", CONFIG["proxy"]["control_port"])

    await site_proxy.start()
    await site_control.start()

    main_port = CONFIG["proxy"]["main_port"]
    control_port = CONFIG["proxy"]["control_port"]
    print(f"[proxy] 主代理运行于 http://127.0.0.1:{main_port}")
    print(f"[proxy] 控制接口运行于 http://127.0.0.1:{control_port}")
    print(f"[proxy] 上游 → {CONFIG['proxy']['target']}")
    print(f"[proxy] 数据目录 → {DATA_DIR}")
    print(f"[proxy] PID: {os.getpid()}")
    print("[proxy] 已就绪喵~ (=^･ω･^=)")

    # 保持运行
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        remove_pid()
        print("\n[proxy] 已停止")
```

---

## 第五步：创建 `proxy.sh`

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
            curl -s "http://127.0.0.1:$CONTROL_PORT/status" | python3 -m json.tool 2>/dev/null || echo "[proxy] 控制接口未响应"
        else
            echo "[proxy] 未运行"
        fi
        ;;

    inject)
        # 用法: proxy.sh inject body.json [test_id]
        if [[ ! -f "$2" ]]; then
            echo "用法: $0 inject <请求体JSON文件> [test_id]"
            exit 1
        fi
        test_id="${3:-T$(date +%s)}"
        payload=$(cat "$2")
        # 注入 test_id 到 JSON
        payload=$(echo "$payload" | python3 -c "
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
        echo "用法: $0 {start|stop|status|inject <json_file> [test_id]}"
        ;;
esac
```

```bash
chmod +x proxy.sh
```

---

## 第六步：使用方式

### 启动代理

```bash
cd ~/Projects/claude-local-proxy
./proxy.sh start
```

### 配置 Claude CLI 走代理

```bash
# 方式一：完全通过代理（推荐）
export ANTHROPIC_BASE_URL="http://127.0.0.1:8080"

# 然后正常使用 claude CLI
claude ...
```

### 查看状态

```bash
./proxy.sh status
```

### 注入测试

准备一个测试请求 JSON 文件 `test_payload.json`：

```json
{
  "path": "/v1/messages",
  "method": "POST",
  "headers": {
    "x-api-key": "sk-ant-xxxxx",
    "anthropic-version": "2023-06-01"
  },
  "body": {
    "model": "claude-sonnet-4-6",
    "max_tokens": 100,
    "messages": [
      {"role": "user", "content": "Hello, this is a test message"}
    ]
  }
}
```

然后执行注入：

```bash
./proxy.sh inject test_payload.json my_test_001
```

### 查看保存的数据

```bash
ls -la ~/Projects/claude-local-proxy/data/sessions/$(date +%Y-%m-%d)/
ls -la ~/Projects/claude-local-proxy/data/tests/$(date +%Y-%m-%d)/
```

---

## 隔离原理图

```
┌─────────────────────────────────────────────────────────────────┐
│                     local-claude-proxy                          │
│                                                                 │
│  8080 ─── 主端口（代理转发）                                     │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ 请求进入 → 检查 X-Proxy-Test Header                       │ │
│  │            ├── 无标记 → 正常流量 → 转发 → 响应回 CLI      │ │
│  │            └── 有标记 → 测试流量 → 转发 → 响应存 tests/  │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
│  8081 ─── 控制端口（管理接口）                                   │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ GET  /status  → 查询运行状态                               │ │
│  │ POST /inject  → 注入测试请求（自动带 X-Proxy-Test 标记）  │ │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
│  数据目录                                                        │
│  ├── sessions/  ← 正常流量（CLI 完全感知不到测试的存在）         │
│  └── tests/     ← 测试流量（不会回流到 CLI）                     │
└─────────────────────────────────────────────────────────────────┘

Claude CLI ──┬── 请求1（无标记）──→ 转发 ──→ 响应1 ──→ CLI ✓
             │                    ↑                     
  测试控制器 ──┘── 请求2（有标记）──┘                
                                  └── 响应2 ──→ tests/（不返回给 CLI）
```

---

## 自检清单

- [ ] `proxy.py` 创建完成
- [ ] `proxy.sh` 创建完成
- [ ] `config.yaml` 创建完成
- [ ] `data/sessions/` 和 `data/tests/` 目录创建
- [ ] `pip install aiohttp pyyaml` 安装依赖
- [ ] `./proxy.sh start` 启动成功
- [ ] `./proxy.sh status` 返回运行状态
- [ ] `curl http://127.0.0.1:8080/status` 测试控制接口
- [ ] 设置 `ANTHROPIC_BASE_URL` 后 `claude` 命令正常使用
- [ ] 检查 `data/sessions/` 下有请求记录生成
- [ ] `./proxy.sh inject test_payload.json demo01` 测试注入
- [ ] 检查 `data/tests/` 下有测试结果
