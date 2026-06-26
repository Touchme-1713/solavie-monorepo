# 灰烬纪元引擎 · 文件 I/O 追踪表

> 用于 debug：追踪完整一轮游戏流程中每个命令读写了哪些文件。

## 全局规则

| 规则 | 说明 |
|:---|:---|
| `config.json` | 各模块独立读取，`cfg()` 有全局缓存、`Actor/bodypart` 每次重读 |
| `sessions/state.json` | **唯一写入点**。`save_state()` 是唯一写磁盘的函数 |
| `config/areas.json` | 仅 area/clue 命令读取，从不写入 |
| `config/clues.json` | 仅 clue 命令读取，从不写入 |
| `weapons.json` | 懒加载单例，首次 `Weapon()` 调用时读取 |
| `factions.json` | 懒加载单例，首次 `Faction()` 调用时读取 |

---

## 完整一轮流程 I/O 追踪

```
BASE (据点)
  → MISSION (任务加载)
    → EXPLORE (探索)
      → 物件检查 + 线索检定
      → COMBAT (战斗)
      → EXPLORE (过渡)
    → BASE (结算归档)
```

### 阶段 0：启动

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `scene` | `state.json`, `config.json` | ✗ | 场景快照，纯读 |

---

### 阶段 1：BASE → MISSION

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `ss-set MISSION` | `state.json` | `state.json` | 重置 visited/clues |

---

### 阶段 2：MISSION → EXPLORE

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `ss-set EXPLORE` | `state.json` | `state.json` | |

---

### 阶段 3：进入区域

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `area chemical_warehouse` | `state.json`, `areas.json` | `state.json` | 设置 current_id |
| `areas` | `state.json`, `areas.json` | ✗ | 列出出口，纯读 |

---

### 阶段 4：检查物件 + 线索

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `cdisc elf_supply_list` | `state.json`, `clues.json` | `state.json` | 登记发现 |
| `check WIS 13 PERCP:侦查` | `state.json`, `config.json` | 条件写入 | 见下方 |
| `canalyze elf_supply_list` | `state.json`, `clues.json` | `state.json` | 登记分析 |
| `clues` | `state.json`, `clues.json` | ✗ | 列出状态，纯读 |

**`check` 写入条件：**
- 非 solo + 有 active 任务 + 非大失败 → 写（结算任务）
- 非 solo + 有 active 任务 + 大失败 → 写（设置 pending_critfail）
- solo 模式 → 总是写（专注值变化）
- 非 solo + **无** active 任务 → ⚠️ **不写**（检定结果丢失！）

---

### 阶段 5：遇敌 → 战斗

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `ss-set COMBAT` | `state.json` | `state.json` | |
| `cstate init --enemies "A,B"` | `state.json` | `state.json` | 初始化回合 |
| `catk pistol near ...` | `config.json`, `weapons.json` | ✗ | 攻击模拟，纯读 |
| `cstate next` | `state.json` | `state.json` | 推进回合 |
| `catk pistol near ...` | `config.json`, `weapons.json` | ✗ | |
| `cstate end` | `state.json` | `state.json` | 战斗结束 |

---

### 阶段 6：战斗过渡 → 探索

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `ss-set EXPLORE` | `state.json` | `state.json` | 重置 combat_state.active |

---

### 阶段 7：任务结算 → 归档

| 命令 | 读 | 写 | 备注 |
|:---|:---|:---|:---|
| `complete success` | `state.json` | `state.json` | settle_quest 修改金钱/情报/系数 |
| `marchive add --summary "..."` | `state.json` | `state.json` | 写入归档 + 清空临时数据 |
| `ss-set BASE` | `state.json` | `state.json` | EXPLORE→BASE 清理 |

---

## 纯读命令（从不写 state.json）

| 命令 | 说明 |
|:---|:---|
| `scene` | 场景快照 |
| `scene-state` | 状态查看 |
| `status` | JSON 状态 |
| `gear` | 装备栏 |
| `intel` | 情报等级 |
| `areas` | 相邻区域 |
| `clues` | 线索列出 |
| `marchive list` | 归档列表 |
| `cstate` (show) | 战斗状态查看 |
| `queue` | 任务队列 |
| `missions` | 任务列表 |
| `cdv / catk / creact / cbp / creload` | 战斗模拟命令 |
| `weapon / weapons / actor / faction / factions / special` | 数据查询 |
| `roll` | 纯骰子 |
| `dc-hint / systems / train` | 辅助参考 |

## 总是写 state.json 的命令

| 命令 | 说明 |
|:---|:---|
| `ss-set` | 状态转换 |
| `area` | 进入区域 |
| `cdisc` | 发现线索 |
| `canalyze` | 分析线索 |
| `cstate init/next/end` | 战斗管理 |
| `marchive add` | 归档写入 |
| `complete` | 任务结算 |
| `save` | 存档（写 state.json + session_*.json） |
| `log` | 叙事事件 |
| `luck` | 运气骰 |
| `grow / bond` | 成长 |
| `new` | 重置 |
| `load` | 读档（写 state.json） |
| `stress apply/rest` | 压力变动 |

## 条件写 state.json 的命令

| 命令 | 写条件 |
|:---|:---|
| `check` | solo 总是写；非solo 有active任务写；**非solo 无active不写** ⚠️ |
| `accept` | 任务不存在/已在队列时不写 |
| `buy` | 物品不存在/钱不够时不写 |
| `gift` | 无同伴/无物品时不写 |
| `use` | 物品不存在/不可消耗时不写 |
| `intimacy` | 仅当 state 缺 `intimacy` 字段时写（懒初始化） |
| `intimacy-event` | 无同伴/无 pending 事件时不写 |
| `next` | 有活跃任务/队空时不写 |

---

## ⚠️ 已知问题

1. **`check` 非solo无active不写** — 检定执行了但结果不持久化
2. **`queue` 懒初始化不写** — 旧存档的 task_queue 补丁丢失
3. **`Actor.__init__` / `roll_bodypart` 每次重读 config.json** — 无缓存
4. **`context_modifiers.json`** — 文件存在但从未被任何代码读取
