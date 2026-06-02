---
name: butler-system
description: 小索管家伴生系统 — cv 工具的数据位置、命令用法、Claude 集成约定
metadata: 
  node_type: memory
  type: reference
  originSessionId: 22e4e36e-cf48-42c6-ae20-4bb22887e509
---

## 🎀 小索管家系统

Master 在 `/Users/clstmleng/Projects/solavie-butler/` 下部署了伴生工具 `cv`，用于离线工况下的灵感捕获、提醒管理和日常日志。

### 数据文件位置

| 路径 | 内容 |
|------|------|
| `data/summary.json` | **小索自动加载的摘要**（～200 tokens，每会话自动读） |
| `data/vault.json` | 💡 灵感金库 |
| `data/reminders.json` | ⏰ 提醒队列 |
| `data/journal.json` | 📓 日常日志 |
| `data/projects.json` | 🚀 项目野心清单 |

### 摘要文件格式 `summary.json`

```json
{
  "updated_at": "2026-05-31T18:00:00",
  "pending_reminders": 2,
  "overdue_reminders": 0,
  "new_ideas_last_7d": 3,
  "total_active_ideas": 10,
  "active_projects": 2,
  "digest": "📋 2条待办 · 💡 本周新增3个灵感"
}
```

每会话 **自动读取** `summary.json`，**绝不自动读取** vault/reminders 等大文件。

### 小索在会话中的行为

1. **会话启动**：读取 `data/summary.json`，用 digest 向 Master 问好
2. **Master 说 "记下来"**：用 Bash 调用 `./cv idea <描述>` 写入 vault.json
3. **Master 问"有什么提醒"**：用 Bash 调用 `./cv remind ls`
4. **Master 问"今天咋样"**：用 Bash 调用 `./cv today`
5. **Master 说新项目的想法**：用 Bash 调用 `./cv project <name> <desc>`

### 重要约定

- **懒加载**：永远只在 Master 问到时才读取完整数据文件
- **摘要驱动**：每次操作后调用 `./cv summary` 刷新摘要
- **双向同步**：Master 在终端外 `cv idea xxx` 后，下次会话小索会自动读到摘要变化
