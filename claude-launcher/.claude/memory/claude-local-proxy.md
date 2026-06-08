---
name: claude-local-proxy
description: Claude 本地代理服务 — 拦截并记录所有 Claude CLI ↔ 上游 API 的请求/响应/错误，支持多服务商切换
metadata: 
  node_type: memory
  type: reference
  originSessionId: cb339af4-33b3-4bd5-8aa8-cd16bed1912d
---

# 🔀 Claude 本地代理 (claude-local-proxy)

> **路径**: `/Users/clstmleng/Projects/claude-local-proxy/`
> **进程**: proxy.py (daemon 模式，bash while 循环保活)
> **端口**: 主代理 :8080 / 控制接口 :8081

## 架构

```
Claude CLI --[ANTHROPIC_BASE_URL]--> proxy.py(:8080) --[实际API]--> DeepSeek/Anthropic/OpenAI
```

- Claude CLI 通过 `ANTHROPIC_BASE_URL=http://127.0.0.1:8080` 把所有请求发给本地代理
- 代理根据 `config.yaml` 中的 `active.provider` 决定转发到哪个上游
- 支持三服务商：`anthropic` / `openai` / `deepseek`（当前激活: deepseek）

## 数据目录

### data/sessions/{YYYY-MM-DD}/

**每一次 Claude CLI 发出的请求和收到的响应都会被记录**，包括正常请求和错误。三种文件：

| 前缀 | 类型 | 内容 |
|:----|:----|:------|
| `req_` | 请求快照 | method, path, upstream_url, active_provider, active_model, headers, body |
| `res_` | 响应快照 | status, elapsed_sec, usage (input_tokens/output_tokens), headers, body |
| `err_` | 错误记录 | error (错误类型), path, req_id |

**命名规则**: `{type}_{时间戳}_{短哈希}.json`
- 时间戳格式: `HHMMSSmmmmmm`（时分秒微秒）
- 同一对 req/res 通过 `req_id` 关联

**请求记录格式**:
```json
{
  "type": "request",
  "test_session": null,
  "req_id": "00d442019b1b",
  "time": "2026-06-07T08:14:29.019920+00:00",
  "method": "POST",
  "path": "/v1/messages",
  "upstream_url": "https://api.deepseek.com/anthropic/v1/messages",
  "active_provider": "deepseek",
  "active_model": "deepseek-v4-flash",
  "active_key": "DEEPSEEK_KEY",
  "headers": {...},
  "body": "{\"model\":\"deepseek-v4-flash\",\"messages\":[...]}"
}
```

**响应记录格式**:
```json
{
  "type": "response",
  "test_session": null,
  "req_id": "00d442019b1b",
  "time": "2026-06-07T08:14:31.696063+00:00",
  "status": 200,
  "elapsed_sec": 2.676,
  "usage": {"input_tokens": 5, "output_tokens": 192},
  "headers": {...},
  "body": "{\"id\":\"...\",\"type\":\"message\",...}"
}
```

**错误记录格式**:
```json
{
  "type": "error",
  "req_id": "cedf554ae7d7",
  "error": "upstream_timeout",
  "path": "/v1/messages"
}
```

### data/token_log/{provider}/YYYY-MM-DD.jsonl

按服务商分类的 Token 用量日志。

### data/tests/{YYYY-MM-DD}/

测试流量记录（通过 `X-Proxy-Test` header 标记），与正常流量隔离。

## 错误类型

目前观察到的错误:
| 错误类型 | 含义 |
|:----|:------|
| `upstream_timeout` | 上游 API 响应超时（config.yaml 中 `request_timeout: 120` 秒） |

## 进程管理

```bash
# 查看进程
ps aux | grep proxy.py

# 重启
kill <PID>  # daemon 会自动重启

# 查看日志
cat /Users/clstmleng/Projects/claude-local-proxy/proxy.log
```

**daemon 保活**: bash while 循环，proxy.py 退出后 sleep 2 秒自动重启。

## 配置

`config.yaml` — 端口、超时、服务商定义、模型列表、密钥映射。
`com.solavie.claude-proxy.plist` — launchd 服务定义。

## 错误检查快速命令

```bash
# 查看今天所有错误
cd /Users/clstmleng/Projects/claude-local-proxy
ls data/sessions/$(date +%Y-%m-%d)/err_*.json 2>/dev/null | while read f; do cat "$f"; echo; done

# 统计错误类型
grep -h '"error"' data/sessions/$(date +%Y-%m-%d)/err_*.json 2>/dev/null | sort | uniq -c | sort -rn

# 查看今天的请求/响应数量
echo "请求: $(ls data/sessions/$(date +%Y-%m-%d)/req_*.json 2>/dev/null | wc -l)"
echo "响应: $(ls data/sessions/$(date +%Y-%m-%d)/res_*.json 2>/dev/null | wc -l)"
echo "错误: $(ls data/sessions/$(date +%Y-%m-%d)/err_*.json 2>/dev/null | wc -l)"
```
