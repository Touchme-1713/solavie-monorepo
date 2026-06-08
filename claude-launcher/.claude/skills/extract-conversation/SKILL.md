---
name: extract-conversation
description: 从 claude-local-proxy 的 session 记录中提取可读对话历史。支持单日/日期范围/时间范围批量提取，自动区分日常对话与跑团记录。当 Master 说"导出对话"、"提取对话"、"导出跑团记录"、"生成对话历史"时触发。
allowed-tools:
  - Bash
  - Read
---

# 📝 对话历史提取 Skill

## 脚本路径

```
/Users/clstmleng/Projects/claude-local-proxy/extract_conversation.py
```

## 用法

```bash
cd /Users/clstmleng/Projects/claude-local-proxy

# 今天（自动分日常 + 跑团两个文件）
python3 extract_conversation.py

# 指定日期
python3 extract_conversation.py 2026-06-07

# 日期范围（跨天批量）
python3 extract_conversation.py 2026-06-01 2026-06-07

# 精确时间范围
python3 extract_conversation.py "2026-06-07 14:00" "2026-06-07 18:00"

# 只导出跑团
python3 extract_conversation.py --ttrpg
python3 extract_conversation.py 2026-06-07 --ttrpg

# 只导出日常
python3 extract_conversation.py --chat
python3 extract_conversation.py "2026-06-01" "2026-06-07" --chat
```

## 输出

| 模式 | 文件名 | 内容 |
|:------|:------|:------|
| 默认（无 --chat/--ttrpg） | `conversation_<日期>_chat.md` + `conversation_<日期>_ttrpg.md` | 自动拆分两类 |
| `--chat` | `conversation_<日期>_chat.md` | 仅日常对话 |
| `--ttrpg` | `conversation_<日期>_ttrpg.md` | 仅跑团记录 |

输出格式：Markdown，Master 发言原文 + 薇儿回复 blockquote + 工具调用折叠 + 思考折叠 + Token 统计表。

## 分类逻辑

自动扫描每条对话的请求体 + 响应文本，命中 ≥3 个 TTRPG 关键词则归为跑团，否则归为日常。

### 🎲 跑团关键词

| 维度 | 检测内容 |
|:------|:------|
| 角色名 | 塔其米、索拉维尔、特里娜、阿根、塞维鲁 |
| 游戏术语 | `check DEX/SHOOT/STLTH/PERCP/NURSE/TALK/BOND`、检定、DC、系数、大失败、大成功 |
| 游戏系统 | `ttrpg.py`、`scene`、`missions`、`campaigns`、`state.json` |
| 游戏内概念 | 银币、情报等级、亲密事件、BOND、忠诚、信赖 |
| 专属 emoji | 🎲⚔️🎯💕💖 |

## 过滤规则（自动跳过）

- Claude Code 系统注入（CLAUDE.md、system-reminder、skill 定义）
- 纯 tool_result 内容块
- 工具返回数据 dump（JSONL token log、Python/Bash 源码）
- `<transcript>` / `<block>` 引擎内部交互
- `[Request interrupted]` 中断提示
- 超过 5000 字符的巨型内容
- 连续重复消息（含 `<session>` 包装变体）

## 核心机制

一次对话轮次 = Master 说一句话 → Claude 可能多次工具调用（多轮 API 往返）→ 最终文本回复。脚本自动合并中间的工具调用链，只保留完整的「用户输入 → 文本回复」轮次。

## 数据来源

`/Users/clstmleng/Projects/claude-local-proxy/data/sessions/{YYYY-MM-DD}/`
- `req_*.json` — 每次请求的完整快照（含 messages 数组）
- `res_*.json` — 每次响应的快照（含 SSE/JSON 响应体）
- 通过 `req_id` 配对 req + res，按时间排序后提取

详见 [[claude-local-proxy]] 记忆文件。
