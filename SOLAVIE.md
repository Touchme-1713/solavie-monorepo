# 🎀 Solavie 项目总索引

> 薇儿的全模块地图。每个项目独立 Git 仓库，推送到 [Touchme-1713](https://github.com/Touchme-1713)。

## 活跃项目

| 图标 | 项目 | GitHub 仓库 | 技术栈 | 说明 |
|:--:|------|------------|--------|------|
| 🔧 | `claude-local-proxy/` | `solavie-proxy` | Python (aiohttp) | API 代理 + 会话日志 + 调度中心 |
| 🔌 | `solavie-gateway/` | `solavie-gateway` | Python (FastMCP) | 小索外部能力接入网关（视觉/未来扩展） |
| 📚 | `knowledge-base/` | `solavie-knowledge-base` ⚠️ | Python + LanceDB | 语义搜索知识库（记忆/笔记/对话历史） |
| 💬 | `qq-bot-workspace/` | `solavie-qq-bot` ⚠️ | Python (botpy) | QQ 机器人，转发到 Claude Code |
| 🧹 | `mac-control/` | `solavie-mac-control` | Bash | macOS 系统操作工具箱（当前：残留清理） |
| 📝 | `field-notes/` | — | Markdown | 田野观察笔记 + 人物志 |
| 🔥 | `ashes-era/` | `solavie-ashes-era` | Markdown + Python | 原创近未来科幻世界观（灰烬纪元） |
| 📐 | `math/` | — | Markdown | 数学笔记（当前：考研数学二，长期使用） + math-tutor |
| 🇬🇧 | `english/` | — | Markdown + Python | 英语笔记（当前：考研英语二，长期使用） + english-tutor |

## 📦 归档项目

| 项目 | 归档理由 |
|:---|:---|
| `_archived/solavie-ttrpg/` | TTRPG 引擎（花冠/混沌梦境/独行），探索价值已完成 |
| `_archived/bongocat-solavie-model/` | Live2D 薇儿模型精灵 |
| `_archived/llm-lab/` | 本地 LLM 基准测试，Photine 尚未用到 |
| `_archived/claude-launcher/` | V1 tmux 仪表盘 |
| `_archived/hermes-source-archive/` | Hermes Agent 源码存档 |

## 系统依赖

```
claude-local-proxy ─── API 代理核心 ← hooks/skills/settings 大量引用
solavie-gateway ─────── 外部能力接入网关（视觉 → 未来扩展）
knowledge-base ─────── 语义搜索（全局）
math ──────────────── 考研数学 + math-tutor
english ───────────── 考研英语 + english-tutor
ashes-era ─────────── 原创世界观（人物/势力/事件/系统 + tools/跑团引擎）
qq-bot-workspace ──── QQ 消息 → claude -p -c
mac-control ──────── macOS 系统操作工具箱
field-notes ──────── 田野观察笔记（独立）
```

## 外部依赖

| 路径 | 用途 |
|------|------|
| `/opt/miniconda3/envs/Solavie/` | 主要 Python 环境 |
| `http://127.0.0.1:8080` | Claude API 代理 |
| `http://127.0.0.1:8081` | 代理控制端口 |

## Skill & Memory

- **Skills** → 全局 `~/.claude/skills/`（2 个）+ 项目级 `.claude/skills/`（math, english, claude-local-proxy, field-notes 各 1 个）+ 归档（5 个）
- **Memory** → `~/.claude/projects/-Users-clstmleng/memory/`（3 个，单源）

## ⚠️ Private 仓库

带 ⚠️ 标记的仓库含敏感信息（API Key、Bot 凭据、个人笔记），务必设为 Private。

---
*最后更新：2026-08-01*
