# TTRPG Skill V2.1 — 互斥锁 & 确认制

**日期**：2026-06-05
**触发**：V2.0 跑团会话中一次接了 5 个任务，导致任务丢失&检定前无确认

## 改动内容

### ttrpg.py 脚本

| 改动 | 说明 |
|------|------|
| `accept` 互斥锁 | 已有 active 任务时，自动推入队列而非覆盖 |
| `accept --force` | 强制覆盖 active 任务（仅 GM 排错用） |
| 新增 `queue` 命令 | 查看进行中任务 + 队列列表 |
| 新增 `next` 命令 | 完成当前任务后弹出队列第一个为 active |
| 旧存档兼容 | 缺少 task_queue 字段时自动初始化为空数组 |

### SKILL.md

| 新增章节 | 核心规则 |
|------|------|
| ⛓️ 单任务铁律 | 同一时间只能有一个 active 任务；多任务必须排队逐个处理 |
| 🎮 检定前确认 | 每次检定前必须列出行动选项，等 Master 选择后再掷骰 |

## 队列使用示例

```bash
# 第一个任务
python ttrpg.py accept q005    # → active

# 后续任务（自动进入队列）
python ttrpg.py accept q007    # → 队列[1]
python ttrpg.py accept q006    # → 队列[2]

# 查看状态
python ttrpg.py queue          # 进行中+队列一览

# 完成当前任务
python ttrpg.py complete great # 结算

# 推进队列
python ttrpg.py next           # 队列[1] → active
python ttrpg.py complete success
python ttrpg.py next           # 队列[2] → active
```
