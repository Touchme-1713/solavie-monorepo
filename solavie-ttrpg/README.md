# 🎲 Solavie TTRPG · 猫娘 GM 跑团

> 一个文件夹，复制到任何装了 Claude CLI 的机器上就能跑。
> 敲 `claude` → 猫娘 GM 薇儿登场 → 引导你创建角色 → 开始冒险！

## 🚀 快速上手（3 分钟）

### 1. 前提条件

- 安装了 [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code)
- Python 3（macOS/Linux 自带或 `apt`/`brew` 安装，Windows 需自行安装）

### 2. 启动

```bash
# macOS / Linux / Windows (Git Bash / WSL)
cd solavie-ttrpg
claude
```

首次启动时薇儿会自动检测 Python、引擎和 API Key——缺什么会告诉你对应平台的安装方式喵~ 也可以手动跑 `bash setup.sh`（仅 macOS/Linux）。

### 3. 平台安装速查

| 需求 | macOS | Linux | Windows |
|:------|:------|:------|:------|
| 🐍 Python 3 | 系统自带 | `apt install python3` | `winget install Python.Python.3.12` |
| 🤖 Claude CLI | `npm install -g @anthropic-ai/claude-code` | 同左 | 同左 |
| 🔑 API Key | 编辑 `~/.claude/settings.json` | 同左 | `%USERPROFILE%\.claude\settings.json` |

### 4. 开玩

### 3. 之后每次

```bash
cd solavie-ttrpg
claude
# → 🏰 欢迎回来，{你的角色名}！
```

## 📁 项目结构

```
solavie-ttrpg/
├── CLAUDE.md          ← 薇儿的 GM 人格 + 游戏规则
├── ttrpg.py           ← 骰子引擎（Python CLI，零依赖）
├── campaigns/
│   └── default/
│       ├── config.json    ← 战役设定（任务/商店/NPC/情报）
│       └── sessions/
│           └── state.json ← 存档
└── README.md
```

## 🎯 游戏机制

**检定公式**：`(d20 + 属性修正) × 随从系数`

- 6 项属性：STR DEX CON INT WIS CHA
- 6 项系数：SHOOT STLTH PERCP NURSE TALK BOND
- 5 档评级：失败 / 勉强 / 成功 / 大成功 / 传奇
- 任务 × 训练 × 商店 × 情报 × 亲密

## 🎭 角色系统

- **主角**：自定义名字、外貌、背景、职业（5 种模板 + 自由分配）
- **随从**（可选）：自定义 NPC 同伴，通过系数成长变强
- **世界观**（可选）：经典奇幻 / 东方武侠 / 现代都市 / 末世 / 自由叙述

## ⚙️ 切换战役

```bash
# 创建新战役（不影响旧存档）
mkdir -p campaigns/new-world/sessions
cp campaigns/default/config.json campaigns/new-world/config.json
# 下次启动 claude 时，用 --campaign new-world 或修改 CLAUDE.md 的默认值
```

## 📝 许可

MIT — 自由使用、修改、分发。
