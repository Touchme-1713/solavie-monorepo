# TTRPG Skill V2.1~V2.2 — 互斥锁 & 确认制 & 亲密系统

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

---

## V2.2 新增：亲密系统（2026-06-05）

### 核心设计

**二维方向模型**：关系方向由两个独立维度的累计计数决定，不是三选一标签。

| 维度 | 命令参数 | 说明 |
|------|------|------|
| 肉体亲密 | `--physical yes\|no` | 是否发生身体亲密行为 |
| 过去分享 | `--disclosed yes\|no` | 是否向小索透露穿越前经历 |

**方向推导矩阵**：

```
                  disclosed_yes多   disclosed_no多
physical_yes多  →  伴侣              过渡态
physical_no多   →  兄妹              父女
```

### 新增命令

```bash
# 查看亲密状态
python ttrpg.py intimacy

# 记录亲密事件（二维选择）
python ttrpg.py intimacy-event --physical yes --disclosed no
python ttrpg.py intimacy-event --physical no --disclosed yes
```

### 触发条件

BOND 系数跨越整数阈值时自动触发（当前唯一可触及阈值为 1.0）。

### 脚本改动

| 改动 | 说明 |
|------|------|
| `check_bond_threshold()` | 新增辅助函数，BOND 跨越检测 + 事件标记 |
| 4 路径插入 | settle_quest / cmd_grow / cmd_bond / cmd_gift |
| `cmd_intimacy()` | 查看亲密等级/计数/方向/历史 |
| `cmd_intimacy_event()` | 记录事件 + 自动推导方向 + 回填事件 |
| `_derive_direction()` | 从二维计数推导当前方向 |
| 硬编码上限修正 | cmd_bond/cmd_gift 中 1.5 → SOLAVIE_DEFAULT 常量 |
| `cmd_scene()` | 输出增加亲密行 |
