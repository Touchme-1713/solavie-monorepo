# 🎀 Solavie 项目总索引

> 薇儿的全模块地图。每个项目独立 Git 仓库，推送到 [Touchme-1713](https://github.com/Touchme-1713)。

## 模块一览

| 图标 | 项目 | GitHub 仓库 | 技术栈 | 说明 |
|:--:|------|------------|--------|------|
| 🔧 | `claude-local-proxy/` | `solavie-proxy` | Python (aiohttp) | API 代理 + 会话日志 + 调度中心 |
| 👁️ | `solavie-vision-mcp/` | `solavie-vision-mcp` | Python (FastMCP) | 图像分析 + OCR + TTS MCP 服务器 |
| 🎲 | `solavie-ttrpg/` | `solavie-ttrpg` | Python (stdlib) | TTRPG 引擎 + 花冠/灰烬纪元/混沌梦境 |
| 📚 | `knowledge-base/` | `solavie-knowledge-base` ⚠️ | Python + LanceDB | 知识库 + 考研笔记 + TTRPG 世界设定 |
| 💬 | `qq-bot-workspace/` | `solavie-qq-bot` ⚠️ | Python (botpy) | QQ 机器人，转发到 Claude Code |
| 🧪 | `llm-lab/` | `solavie-llm-lab` | Python (MLX/Ollama) | 本地 LLM 基准测试工具 |
| 🐱 | `bongocat-solavie-model/` | `solavie-bongocat-model` | Live2D 资源 | 薇儿定制 BongoCat 模型精灵 |
| 📦 | `claude-launcher/` | `solavie-launcher-v1` | Bash | V1 tmux 仪表盘 [已归档] |

## 系统依赖

```
claude-local-proxy ─── API 代理核心 ← hooks/skills/settings 大量引用
solavie-vision-mcp ─── 视觉 + TTS 服务
knowledge-base ─────── 语义搜索 ← bot/hooks/skills 引用
solavie-ttrpg ─────── TTRPG 引擎 ← skills/settings 引用
qq-bot-workspace ──── QQ 消息 → claude -p -c
llm-lab ───────────── 本地模型测试（独立）
bongocat-solavie-model ─ 桌面猫猫素材（独立）
claude-launcher ───── V1 仪表盘 [已归档，hooks 仍活跃]
```

## 外部依赖

| 路径 | 用途 |
|------|------|
| `/opt/miniconda3/envs/Solavie/` | 主要 Python 环境 |
| `~/kokoro-venv/` | Kokoro TTS 独立环境 |
| `~/Models/Kokoro-ONNX-service/` | TTS 模型服务 |
| `/tmp/claude-tts.sock` | TTS IPC 套接字 |
| `/tmp/claude-catgirl-state` | 仪表盘状态信号 |
| `http://127.0.0.1:8080` | Claude API 代理 |
| `http://127.0.0.1:8081` | 代理控制端口 |

## Skill & Memory

- **Skills** → `~/.claude/skills/`（12 个，单源）
- **Memory** → `~/.claude/projects/-Users-clstmleng-Projects/memory/`（30 个，单源）

## ⚠️ Private 仓库

带 ⚠️ 标记的仓库含敏感信息（API Key、Bot 凭据、个人笔记），务必设为 Private。

---
*最后更新：2026-07-02*
