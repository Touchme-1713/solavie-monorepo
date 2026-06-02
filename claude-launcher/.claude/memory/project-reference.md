---
name: project-reference
description: claude-launcher（猫娘仪表盘）与 solavie-butler（小索管家）的完整项目结构索引与脚本说明
metadata: 
  node_type: memory
  type: reference
  originSessionId: 22e4e36e-cf48-42c6-ae20-4bb22887e509
---

# 🎀 小索工作区 · 完整项目索引

## 一、项目总览

Master 在 `/Users/clstmleng/Projects/` 下维护两个关联项目：

| 项目 | 路径 | 用途 |
|------|------|------|
| 🐱 claude-launcher | `.../claude-launcher/` | tmux 猫娘仪表盘 — 左栏像素动画 + 右栏系统监控 + 底栏 Claude Code |
| 🎀 solavie-butler | `.../solavie-butler/` | 小索管家伴生工具 — 离线灵感捕获 + 提醒管理 + 日志记录 + 项目追踪 |

**关系**：solavie-butler 是 claude-launcher 的**扩展层**，提供 Claude 离线时的数据入口。Claude 会话中通过 memory + skills + shell 命令操作两个系统的数据。

---

## 🎀 版本里程碑

**当前版本：Solavie V1.0**（2026-06-02 正式落地）
- 历经一周从 V0.94 迭代到 V1.0
- 仪表盘 3 窗格布局已定型（未来多个大版本不再修改，除非硬件/架构升级）
- 下一阶段：**V1.x 系列 → 基础功能深化维护**

### 版本算法（tag 基准法）

```bash
SOLAVIE_MAJOR=1                              # 大版本，手动标记
SOLAVIE_VERSION_BASELINE=100                 # V1.0 宣布时的总 commit 数
_cmt=$(git rev-list --count HEAD)            # 当前总 commit 数
SOLAVIE_MINOR=$((_cmt - SOLAVIE_VERSION_BASELINE))   # 小版本 = 增量
SOLAVIE_DISPLAY_VERSION="V${MAJOR}.${MINOR}"
```

**原理**：V1.0 时 commit=100，之后每多一个 commit，小版本 +1。宣布 V2.0 时更新 MAJOR 和 BASELINE 即可。

| 事件 | commit 数 | 显示版本 |
|------|-----------|---------|
| V1.0 宣布 | 100 | V1.0 |
| 多了 5 个 commit | 105 | V1.5 |
| 多了 27 个 commit | 127 | V1.27 |
| V2.0 宣布（重置 BASELINE=300） | 300 | V2.0 |

---

## 二、🐱 claude-launcher —— 猫娘仪表盘

### 2.1 项目结构

```
claude-launcher/
├── claude-launcher.sh       # 🚀 入口脚本（动态布局版，当前使用）
├── solavie.sh               # 🚀 入口脚本（固定比例版，旧版/备用）
├── CLAUDE.md                # 📖 小索身份与行为准则
├── README.md                # 📖 项目说明文档
├── tweakcc-preset.json      # 🎨 TweakCC 猫娘主题预设
├── .gitignore
│
├── dashboard/               # ⚙️ 仪表盘核心
│   ├── config.sh            #   全局配置（帧尺寸、布局、进度条等）
│   ├── catgirl_pane.sh      #   🐱 pane0：猫娘像素动画（文本帧版）
│   ├── monitor_pane.sh      #   📊 pane1：系统监控（CPU/MEM/Token/Git）
│   └── frames/              #   🎞️ 手绘文本像素帧素材
│       ├── idle/frame.txt
│       ├── thinking/frame.txt
│       ├── working/frame.txt
│       └── waiting/frame.txt
│
├── hooks/                   # 🪝 Claude Code 状态信号钩子
│   ├── hooks.json           #   钩子配置（注册到 claude settings）
│   └── state-signal.sh      #   📡 信号脚本（写入 /tmp/claude-catgirl-state）
│
└── .claude/                 # 🤖 Claude 配置
    ├── settings.local.json  #   权限白名单
    ├── commands/
    │   └── catgirl.md       #   /catgirl 命令定义
    └── skills/
        ├── catgirl-config/  #   🐱 仪表盘配置管理 skill
        │   ├── SKILL.md
        │   └── scripts/config-manager.sh
        ├── capture/         #   💡 灵感捕获 skill
        │   └── SKILL.md
        └── story-writer/    #   📖 小说写作 skill
            ├── SKILL.md
            └── scripts/story-writer.py
```

### 2.2 启动器脚本

#### claude-launcher.sh（当前使用，动态布局版）

创建 3 窗格 tmux 会话 `claude-catgirl`：

```
┌── pane0 (猫娘动画) ────┬── pane1 (系统监控) ──┐  顶栏 = 100-bot%
│  TEXT_FRAME_W×H 居中    │ CPU ██████░░ 50%    │
│  Master 手绘像素画      │ MEM ███░░░░░ 30%    │
│  按状态自动切换         │ Git · Token 统计    │
│  ← LAYOUT_P0_PCT% →    │← 自适应填满 ──→    │
├──────────────────────────────────────────────┤
│          pane2 · Claude Code                  │  底栏 = bot%
│          LAYOUT_BOTTOM_PCT%                   │
└──────────────────────────────────────────────┘
```

**关键逻辑**：
- 通过 `systemd` 使用 `/opt/homebrew/bin/bash`（来自 brew）
- 从 `config.sh` 读取 `LAYOUT_BOTTOM_PCT`（底栏占比）和 `LAYOUT_P0_PCT`（顶栏左占比）
- 用 `stty size` 获取终端尺寸动态计算布局
- 自动清理旧会话、设置 tmux 边框美化
- 发送启动命令后附加到会话

**退出方式**：关闭 tmux 窗口 或 `tmux kill-session -t claude-catgirl`

#### solavie.sh（旧版，固定比例版）

功能相同，但使用固定比例（底栏 85%、猫娘 38%、监控 62%），无 `config.sh` 动态布局计算。保留作备用。

### 2.3 仪表盘脚本

#### dashboard/config.sh —— 全局配置

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `TEXT_FRAME_W` | `150` | 像素帧宽度（字符数） |
| `TEXT_FRAME_H` | `75` | 像素帧高度（行数） |
| `LAYOUT_BOTTOM_PCT` | `85` | 底栏 Claude Code 占比（%） |
| `LAYOUT_P0_PCT` | `30` | 顶栏猫娘区占比（%） |
| `LAYOUT_MIN_LEFT` | `30` | 猫娘区最小宽度兜底 |
| `LAYOUT_MIN_RIGHT` | `60` | 监控区最小宽度兜底 |
| `WIDGET_ORDER` | `"cpu mem state gitclock"` | 监控组件顺序 |
| `STATE_SIGNAL_FILE` | `/tmp/claude-catgirl-state` | 状态信号文件 |
| `BAR_TOTAL` | `10` | 进度条段数 |
| `BAR_FILL` | `█` | 进度条已用字符 |
| `BAR_EMPTY` | `░` | 进度条空闲字符 |
| `POLL_INTERVAL` | `0.3` | 状态检测间隔（秒） |

#### dashboard/catgirl_pane.sh —— 猫娘像素动画（pane0）

- **状态检测**（两种方式，优先级从高到低）：
  1. 钩子信号文件 `/tmp/claude-catgirl-state`（`thinking/working/waiting/idle`）
  2. Claude session JSON 的状态 + CPU 负载推断
- **帧渲染**：
  - 有 `frame.txt` → 读取手绘像素画，自动居中 + 水平裁剪防换行
  - 无 `frame.txt` → 文字 fallback（显示"小索思考中..."等）
- 支持四种状态：`idle / thinking / working / waiting`
- 循环间隔由 `POLL_INTERVAL` 控制，检测到状态变化才重绘

#### dashboard/monitor_pane.sh —— 系统监控（pane1）

- **启动流程**：显示问候画面（约 0.8s）→ 进入监控循环
- **监控内容**（简约状态栏 4 行）：
  - CPU 进度条 + 百分比
  - MEM 进度条 + 百分比
  - 状态图标 + Token 统计（总输出 / 上轮）
  - Git 分支 + 修改数 + 最近 commit + 会话时长
- **数据来源**：
  - CPU: `ps -A -o %cpu=` 求和 ÷ 核心数
  - MEM: `vm_stat` pages_active × pagesize
  - Token: 解析 `.claude/projects/<project>/<sid>.jsonl` 中的 `output_tokens`
  - Git: `git rev-parse/status/log` 标准命令
- 循环间隔 1 秒

### 2.4 状态信号钩子

#### hooks/hooks.json —— 钩子注册

注册四个钩子事件：

| 事件 | 信号 | 触发场景 |
|------|------|---------|
| `UserPromptSubmit` | `thinking` | Master 提交问题后 |
| `PostToolUse` | `working` | 小索执行工具时 |
| `SessionStart` | `idle` | 会话开始时 |
| `Stop` | `idle` | 会话结束时 |

需要在 Claude 项目的 settings.json 中注册此 hooks.json 才能生效。

#### hooks/state-signal.sh —— 信号写入脚本

接收参数 `thinking/working/waiting/idle`，写入 `$STATE_SIGNAL_FILE`（默认 `/tmp/claude-catgirl-state`）。

### 2.5 Skills / 命令

| Skill | 触发方式 | 功能 |
|-------|---------|------|
| 🐱 catgirl-config | `/catgirl-config` | 查看/修改仪表盘配置，切换预设，重启 |
| 💡 capture | `/capture` | 记录灵感到 cv 管家系统 |
| 📖 story-writer | `/story-writer` | 通过 DeepSeek API 写小说 |
| /catgirl | 命令 `/catgirl` | 快捷操作仪表盘（status/list/anim/width/bars/preset/restart/check） |

### 2.6 TweakCC 预设

`tweakcc-preset.json` 包含猫娘风格的自定义配置：
- 思考动词（8 条猫娘口吻）
- Spinner 动画（🐱→😺→😸 循环）
- 粉紫主题配色
- 用户消息前缀 `💬 Master:`
- Banner `🐱 小索来啦~`

---

## 三、🎀 solavie-butler —— 小索管家系统

### 3.1 项目结构

```
solavie-butler/
├── cv              # 🎯 主程序（Python 3，单文件，可执行）
├── data/           # 💾 数据目录
│   ├── vault.json      # 💡 灵感金库
│   ├── reminders.json  # ⏰ 提醒队列（支持三类 + 项目关联）
│   ├── journal.json    # 📓 日常日志
│   ├── projects.json   # 🚀 项目野心追踪
│   ├── summary.json    # 📋 摘要（供 Claude 读取，~200 tokens）
│   ├── config.json     # ⚙️ 配置（notify_cmd）
│   ├── projects/       # 📂 三大项目文件目录
│   │   ├── solavie-upgrade.md  # 🎀 小索升级
│   │   ├── wuce-affairs.md     # 🏢 武测事务
│   │   └── new-projects.md     # 🚀 新项目规划
│   ├── check.log       # launchd 检查日志
│   └── check.err       # launchd 错误日志
```

### 3.2 cv 命令参考

**灵感类**：
```
cv idea <描述>               记录灵感（支持 #tag）
cv idea ls [--tag <标签>]    查看灵感列表（可按标签筛选）
cv idea rm <id>              删除灵感
```

**提醒类（三类提醒）**：
```
cv remind <内容> [时间] [选项]    设置提醒（类型自动推断）
cv remind ls                       分组查看（定期/临期/挂起）
cv remind done <id>                标记完成
cv remind rm <id>                  删除提醒
```
**类型自动推断规则**：
- 有 `+30m` / `2026-06-01` 等时间 → **⏰ 临期事件**（限时 ddl）
- 有 `weekly@tue 10:00` 等周期 → **🔁 定期事件**（规律任务，自动续期）
- 无时间参数 → **💤 挂起事件**（暂时不做但不能忘）

**时间格式**：
- `+30m` / `+2h` / `+1d` — 相对时间
- `2026-06-01` / `2026-06-01 15:30` — 绝对日期
- `weekly@tue 10:00` — 每周二10点（`mon/tue/wed/thu/fri/sat/sun`）
- `daily@09:00` — 每天9点
- `monthly@1 09:00` — 每月1日9点

**选项**：
- `--project <solavie|wuce|newproject>` — 关联到大项（自动归类到对应 .md 文件）
- `--priority <high|medium|low>` — 优先级（临期有效，高优显示 🔴）
- 文本前缀 `[solavie]` / `[wuce]` / `[newproject]` 也可自动识别项目

**定期事件生命周期**：到期弹窗 → 自动计算下次时间 → 重置通知状态（用户可 `cv remind done` 永久停止）

**日志类**：`cv log <内容>`

**项目类**：
```
cv project <名称> <描述>     记录项目野心
cv project ls                查看项目清单
cv project rm <id>           删除项目
```

**每日概览**：`cv today` —— 按类型分组显示今日事件

**摘要**：`cv summary` —— 更新并显示摘要

**检查到期提醒**：`cv check` —— 供 launchd 调用，到期发 macOS 通知 + 定期续期

**启动 launchd**：`cv bootstrap` —— 安装定时服务

### 3.3 数据文件格式

**vault.json**（灵感金库）：
```json
{"ideas": [{"id": "v260531181401123", "text": "描述", "tags": ["ai"], "created_at": "...", "status": "active"}]}
```

**reminders.json**（提醒队列，三类+项目关联）：
```json
{"reminders": [
  {"id": "r...", "text": "学习英语", "type": "periodic",
   "project": "solavie", "priority": "medium",
   "schedule": "weekly@tue 10:00", "due_at": "2026-06-02T10:00:00",
   "notified": false, "done": false, "created_at": "..."},
  {"id": "r...", "text": "交报告", "type": "due",
   "project": "wuce", "priority": "high",
   "due_at": "2026-06-15T09:00:00",
   "notified": false, "done": false, "created_at": "..."},
  {"id": "r...", "text": "加语音", "type": "pending",
   "project": "solavie", "priority": "medium",
   "due_at": "",
   "notified": false, "done": false, "created_at": "..."}
]}
```

**summary.json**（摘要，Claude 每会话自动读取）：
```json
{"updated_at": "...", "pending_reminders": 2, "overdue_reminders": 0, "new_ideas_last_7d": 3, "total_active_ideas": 10, "active_projects": 2, "digest": "2条待办 · 本周3个新灵感"}
```

### 3.4 launchd 后台服务

- **Label**: `com.solavie.butler`
- **位置**: `~/Library/LaunchAgents/com.solavie.butler.plist`
- **间隔**: 每 60 秒运行一次 `cv check`
- **到期行为**: 发送 macOS 通知中心弹窗（osascript）
- **安装**: `cv bootstrap`（自动创建并加载 plist）
- **日志**: `data/check.log` / `data/check.err`

### 3.5 ID 生成规则

格式：`{前缀}{年月日时分秒}{3位随机数}`
- 灵感: `v260531181401123`
- 提醒: `r260531181401456`
- 日志: `j260531181401789`
- 项目: `p260531181401012`

---

## 四、🤖 Claude 集成层

### 4.1 记忆文件（Memory）

位置：`/Users/clstmleng/.claude/projects/-Users-clstmleng-Projects/memory/`

| 文件 | 用途 |
|------|------|
| `butler-system.md` | 小索管家系统的数据位置、命令引用、Claude 集成约定 |
| `self-check-mode.md` | 自检模式触发行为：cd 到项目根目录，展示本索引 |
| `project-reference.md` | **本文件** — 完整项目索引与脚本说明 |

### 4.2 CLAUDE.md 中的小索行为（claude-launcher/CLAUDE.md）

关键条款：
- 每会话自动读取 `data/summary.json` 问好（~200 tokens）
- 绝不自动读取 vault/reminders 等大文件（懒加载）
- 操作后调用 `./cv summary` 刷新摘要
- "记下来" → 调用 capture skill 或直接 `./cv idea <text>`
- 永远不直接修改文件，展示 diff 等待确认

### 4.3 全局设置

**settings.json**（全局）：`/Users/clstmleng/.claude/settings.json`
- DeepSeek 代理配置（ANTHROPIC_BASE_URL）
- `additionalDirectories` 包含 `/Users/clstmleng/Projects`
- 主题 dark，语言 chinese

**settings.local.json**（局部）：`/Users/clstmleng/.claude/settings.local.json`
- 权限白名单包括 `Bash(*solavie-butler/cv*)`

**PATH 配置**（在 `~/.zshrc` 中）：
```bash
PATH="$PATH:/Users/clstmleng/Projects/solavie-butler"
```

---

## 五、🚀 启动与使用总览

### 启动猫娘仪表盘
```bash
cd ~/Projects/claude-launcher && ./claude-launcher.sh
```

### 离线记灵感
```bash
cv idea "好点子 #tag"
```

### 设提醒
```bash
cv remind "做某事" +30m
```

### 在 Claude 会话中
- "小索记下来：XXX" → 自动捕获灵感
- "今天咋样喵" → 展示 `cv today`
- "有什么待办" → 展示 `cv remind ls`
- "自检模式" → 展示本索引文档

---

## 六、⚠️ 常见排错

| 问题 | 排查 |
|------|------|
| 仪表盘不启动 | `brew list tmux` 检查依赖，`which bash` 检查 bash 路径 |
| 猫娘不切换状态 | `cat /tmp/claude-catgirl-state` 检查信号文件 |
| 提示缺少权限 | 检查 `.claude/settings.local.json` 的 allow 列表 |
| cv 找不到命令 | `source ~/.zshrc` 刷新 PATH，或使用全路径 |
| launchd 不工作 | `launchctl list \| grep solavie` 检查状态 |
| Token 不显示 | 检查是否有活跃的 Claude session JSONL 文件 |
