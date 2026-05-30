---
name: catgirl-config
description: 管理和调整猫娘仪表盘（dashboard）的所有配置项。包括：查看配置、修改动画参数（帧数/速度/模式）、切换预设方案、验证配置完整性、重启仪表盘、检查运行状态。适用于 claude-launcher 项目中的 tmux 仪表盘系统。当用户提到"调整仪表盘"、"修改猫娘"、"配置动画"、"切换预设"等关键词时触发。
allowed-tools:
  - Bash
  - Read
  - Edit
---

# 🐱 猫娘仪表盘配置管理 Skill

## 项目路径

```
/Users/clstmleng/Projects/claude-launcher
```

## 配置文件

核心配置位于 **`dashboard/config.sh`**，包含：
- 动画参数（ANIM_CONFIG 数组）
- 渲染参数（CHAFA_SIZE, LEFT_COL_WIDTH 等）
- 进度条样式（BAR_TOTAL, BAR_FILL, BAR_EMPTY）
- 状态检测（POLL_INTERVAL, STATE_SIGNAL_FILE）

## 可用命令

使用配置管理器脚本进行所有操作：

```bash
# 项目根目录
PROJECT=/Users/clstmleng/Projects/claude-launcher

# 查看所有配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh list

# 查看某配置项
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh get CHAFA_SIZE

# 修改配置项
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set LEFT_COL_WIDTH 40

# 应用预设
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset fast

# 验证配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh validate

# 重启仪表盘
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart

# 查看运行状态
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh status
```

---

## 配置详解

### 1️⃣ 动画参数（ANIM_CONFIG）

每个状态有 3 个参数，格式为 `"frames:N;speed:X;mode:M"`：

| 状态 | 用途 | 参数说明 |
|:----:|------|---------|
| `idle` | 待机 | frames=帧数, speed=秒/帧, mode=loop\|ping-pong |
| `thinking` | 思考中 | 同上 |
| `working` | 工作中 | 同上 |
| `waiting` | 等待确认 | 同上 |

**参数详解：**
- **frames**: 帧数量（该状态目录下有多少个 PNG 帧文件，2~6 推荐）
- **speed**: 每帧播放秒数（0.1=极快, 0.5=正常, 2.0=缓慢）
- **mode**: 循环模式
  - `loop` — 1→2→3→1→2→3...（重复动作）
  - `ping-pong` — 1→2→3→2→1→2→3...（来回摆动，更自然）

**示例调整：**

```bash
# 修改思考动画：6帧，每秒2帧（0.5秒/帧），ping-pong模式
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set ANIM_thinking "frames:6;speed:0.5;mode:ping-pong"

# 修改工作动画：3帧，极快（0.1秒/帧），loop模式
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set ANIM_working "frames:3;speed:0.1;mode:loop"
```

### 2️⃣ 渲染参数

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `CHAFA_SIZE` | `28x4` | chafa 输出尺寸（宽x高字符数） |
| `LEFT_COL_WIDTH` | `32` | 猫娘动画区宽度（字符数） |
| `BAR_TOTAL` | `10` | 进度条总段数 |
| `BAR_FILL` | `█` | 进度条已用字符 |
| `BAR_EMPTY` | `░` | 进度条空闲字符 |

**示例调整：**

```bash
# 猫娘区加宽（适合更宽的像素画）
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set LEFT_COL_WIDTH 40

# 更精细的进度条（20段）
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_TOTAL 20

# 修改进度条字符
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_FILL "■"
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_EMPTY "□"
```

### 3️⃣ 系统参数

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `POLL_INTERVAL` | `0.3` | 状态检测间隔（秒），越小响应越快但越耗电 |

---

## 预设方案

### 1. default — 标准模式
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset default
```
标准均衡配置，适合日常使用。

### 2. relaxed — 慢速省电
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset relaxed
```
动画速度放慢，检测间隔加长，适合长时间挂机时省电。

### 3. fast — 快速响应
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset fast
```
动画更流畅，状态切换响应更快，适合演示或追求体验。

### 4. minimal — 极简布局
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset minimal
```
缩小猫娘区，精简进度条，适合小屏幕终端。

### 5. wide — 宽屏布局
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset wide
```
扩大猫娘区，进度条更精细，适合宽屏显示器。

---

## 工作流示例

### 场景 A：调整思考动画速度

```bash
# 1. 查看当前思考动画配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh get ANIM_thinking
# → 输出: frames:4;speed:0.5;mode:ping-pong

# 2. 改慢一些（1秒/帧）
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set ANIM_thinking "frames:4;speed:1.0;mode:ping-pong"

# 3. 重启仪表盘生效
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart
```

### 场景 B：切换到快速模式并验证

```bash
# 1. 应用快速预设
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset fast

# 2. 验证配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh validate

# 3. 重启
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart
```

### 场景 C：排查仪表盘问题

```bash
# 1. 检查运行状态
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh status

# 2. 验证配置完整性
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh validate

# 3. 重启
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart
```

---

## 像素帧素材管理

帧素材放在 `dashboard/frames/` 下，按状态分目录：

```
dashboard/frames/
├── idle/         待机帧 PNG
├── thinking/     思考帧 PNG
├── working/      工作帧 PNG
└── waiting/      等待帧 PNG
```

**调整动画配置时需保证：** `ANIM_CONFIG` 中的 `frames` 数量 **≤** 对应目录下实际 PNG 文件数量。

**查看现有帧素材：**
```bash
for s in idle thinking working waiting; do
  count=$(ls "$PROJECT/dashboard/frames/$s"/*.png 2>/dev/null | wc -l | tr -d ' ')
  echo "$s: $count 帧"
done
```

---

## TweakCC 集成

如果需要自定义 Claude Code 的思考动词（"Thinking..." → "小索正在思考喵~"）：

```bash
# 运行 TweakCC 交互菜单
npx tweakcc

# 在菜单中配置：
# 1. Thinking Verbs → 填入猫娘口吻的思考词
# 2. Spinner → 选择喜欢的动画
# 3. Theme → 调色

# 升级 Claude 后重应用：
npx tweakcc --apply
```

预设的猫娘思考词参考 `tweakcc-preset.json` 文件。

---

## 快速参考

| 操作 | 命令 |
|------|------|
| 查看全部配置 | `config-manager.sh list` |
| 查看某配置 | `config-manager.sh get <key>` |
| 修改配置 | `config-manager.sh set <key> <val>` |
| 应用预设 | `config-manager.sh preset <name>` |
| 验证配置 | `config-manager.sh validate` |
| 重启仪表盘 | `config-manager.sh restart` |
| 运行状态 | `config-manager.sh status` |
| 启动仪表盘 | `bash claude-launcher.sh` |
| TweakCC 调思考词 | `npx tweakcc` |

### 配置项一览

| 键名 | 类型 | 说明 |
|------|:----:|------|
| `CHAFA_SIZE` | 字符串 | chafa 输出尺寸，如 `"28x4"` |
| `LEFT_COL_WIDTH` | 数字 | 猫娘区宽度，如 `32` |
| `BAR_TOTAL` | 数字 | 进度条分段数，如 `10` |
| `BAR_FILL` | 字符 | 进度条已用，如 `█` |
| `BAR_EMPTY` | 字符 | 进度条空闲，如 `░` |
| `POLL_INTERVAL` | 小数 | 检测间隔秒数，如 `0.3` |
| `ANIM_idle` | 字符串 | 待机动画配置，如 `"frames:3;speed:2.0;mode:ping-pong"` |
| `ANIM_thinking` | 字符串 | 思考动画配置 |
| `ANIM_working` | 字符串 | 工作动画配置 |
| `ANIM_waiting` | 字符串 | 等待动画配置 |
