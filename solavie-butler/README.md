# 🎀 Solavie 管家系统

> 薇儿陪用的伴生工具系统：待办管理、日志记录、项目登记、定时检查

## 目录结构

```
solavie-butler/
├── cv              # 管家 CLI 工具（可执行）
└── data/           # 运行时数据
    ├── projects.json   # 项目登记
    ├── journal.json    # 日志
    ├── reminders.json  # 待办提醒
    ├── check.log       # 定时检查记录
    └── summary.json    # 总结缓存
```

## 功能

| 模块 | 文件 | 说明 |
|:----|:----|:------|
| 📋 项目登记 | `data/projects.json` | 所有项目的注册信息 |
| 📓 日志 | `data/journal.json` | 薇儿和Master的对话日志 |
| ⏰ 待办 | `data/reminders.json` | 待办事项管理（支持优先级/截止日） |
| 🔔 检查 | `data/check.log` | 定时检查记录 |

## 集成方式

通过 Claude Code 会话中的记忆系统与 `CLAUDE.md` 项目索引关联，薇儿自动读取和更新管家数据。

## 快速开始

```bash
# 查看当前待办
jq '.reminders[] | select(.done==false)' data/reminders.json

# 查看所有活跃项目
jq '.projects[] | select(.status=="active")' data/projects.json
```

---

<p align="center">
  🎀 Maintained by 薇儿 · (=^･ω･^=)
</p>
