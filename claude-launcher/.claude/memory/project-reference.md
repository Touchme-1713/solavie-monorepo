---
name: project-reference
description: claude-launcher（猫娘仪表盘）与 solavie-butler（薇儿管家）的完整项目结构索引与脚本说明
metadata: 
  node_type: memory
  type: reference
  originSessionId: 22e4e36e-cf48-42c6-ae20-4bb22887e509
---

# 🎀 薇儿工作区 · 完整项目索引

## 一、项目总览

Master 在 `/Users/clstmleng/Projects/` 下维护 claude-launcher 项目及其关联子系统：

| 项目 | 路径 | 用途 |
|------|------|------|
| 🐱 claude-launcher | `.../claude-launcher/` | tmux 猫娘仪表盘 — 左栏像素动画 + 右栏系统监控 + 底栏 Claude Code |

> 其余子系统（ssh-warden, claude-local-proxy, knowledge-base, solavie-ttrpg 等）均为独立 git 仓库，各有自己的 README 和文档。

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
├── CLAUDE.md                # 📖 薇儿身份与行为准则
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
  - 无 `frame.txt` → 文字 fallback（显示薇儿思考中..."等）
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
| `PostToolUse` | `working` | 薇儿执行工具时 |
| `SessionStart` | `idle` | 会话开始时 |
| `Stop` | `idle` | 会话结束时 |

需要在 Claude 项目的 settings.json 中注册此 hooks.json 才能生效。

#### hooks/state-signal.sh —— 信号写入脚本

接收参数 `thinking/working/waiting/idle`，写入 `$STATE_SIGNAL_FILE`（默认 `/tmp/claude-catgirl-state`）。

### 2.5 Skills / 命令

| Skill | 触发方式 | 功能 |
|-------|---------|------|
| 🐱 catgirl-config | `/catgirl-config` | 查看/修改仪表盘配置，切换预设，重启 |
| 📖 story-writer | `/story-writer` | 通过 DeepSeek API 写小说 |
| /catgirl | 命令 `/catgirl` | 快捷操作仪表盘（status/list/anim/width/bars/preset/restart/check） |

### 2.6 TweakCC 预设

`tweakcc-preset.json` 包含猫娘风格的自定义配置：
- 思考动词（8 条猫娘口吻）
- Spinner 动画（🐱→😺→😸 循环）
- 粉紫主题配色
- 用户消息前缀 `💬 Master:`
- Banner `🐱 薇儿来啦~`

---

## 三、🔀 claude-local-proxy —— 本地 API 代理

（详见 [[claude-local-proxy]] 记忆文件）

---

## 四、🔐 ssh-warden —— 远程服务器管理

（详见 [[ssh-warden]] 记忆文件）

---

## 五、🤖 Claude 集成层

## 五、🤖 Claude 集成层

### 5.1 记忆文件（Memory）

位置：`/Users/clstmleng/.claude/projects/-Users-clstmleng-Projects/memory/`

| 文件 | 用途 |
|------|------|
| `self-check-mode.md` | 自检模式触发行为：cd 到项目根目录，展示本索引 |
| `project-reference.md` | **本文件** — 完整项目索引与脚本说明 |

### 5.2 CLAUDE.md 中的薇儿行为（claude-launcher/CLAUDE.md）

关键条款：
- 永远不直接修改文件，展示 diff 等待确认
- 读取分析文件、理解架构、找出问题
- 提交 Master 做出的改动（git add + commit + push）

### 5.3 全局设置

**settings.json**（全局）：`/Users/clstmleng/.claude/settings.json`
- DeepSeek 代理配置（ANTHROPIC_BASE_URL）
- `additionalDirectories` 包含 `/Users/clstmleng/Projects`
- 主题 dark，语言 chinese

**settings.local.json**（局部）：`/Users/clstmleng/Projects/claude-launcher/.claude/settings.local.json`
- 权限白名单管理、hooks 配置等

---

## 六、🚀 启动与使用总览

### 启动猫娘仪表盘
```bash
cd ~/Projects/claude-launcher && ./claude-launcher.sh
```

### 在 Claude 会话中
- "自检模式" → 展示本索引文档
- 使用技能系统：`/ttrpg`, `/story-writer`, `/knowledge-base`, `/math-tutor`, `/english-tutor` 等

---

## 七、⚠️ 常见排错

| 问题 | 排查 |
|------|------|
| 仪表盘不启动 | `brew list tmux` 检查依赖，`which bash` 检查 bash 路径 |
| 猫娘不切换状态 | `cat /tmp/claude-catgirl-state` 检查信号文件 |
| 提示缺少权限 | 检查 `.claude/settings.local.json` 的 allow 列表 |
| Token 不显示 | 检查是否有活跃的 Claude session JSONL 文件 |
