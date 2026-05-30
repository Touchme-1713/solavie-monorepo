---
name: catgirl-config
description: 管理和调整猫娘仪表盘（dashboard）的所有配置项。包括：查看配置、修改布局参数、切换预设方案、验证配置完整性、重启仪表盘、检查运行状态。适用于 claude-launcher 项目中的 tmux 仪表盘系统。当用户提到"调整仪表盘"、"修改猫娘"、"配置动画"、"切换预设"等关键词时触发。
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
- 帧尺寸参数（TEXT_FRAME_W, TEXT_FRAME_H）
- 布局参数（LAYOUT_LEFT_RATIO, LAYOUT_MIN_LEFT 等）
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
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh get BAR_TOTAL

# 修改配置项
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set LAYOUT_LEFT_RATIO 0.72

# 应用预设
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset wide

# 验证配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh validate

# 重启仪表盘
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart

# 查看运行状态
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh status
```

---

## 配置详解

### 1️⃣ 帧尺寸配置

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `TEXT_FRAME_W` | `80` | Master 手绘文本像素帧宽度（字符数） |
| `TEXT_FRAME_H` | `40` | Master 手绘文本像素帧高度（行数） |

仪表盘根据这些尺寸动态计算窗格布局。

### 2️⃣ 布局配置

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `LAYOUT_LEFT_RATIO` | `0.62` | 左栏（猫娘动画区）占比 |
| `LAYOUT_MIN_LEFT` | `60` | 左栏最小宽度（字符数） |
| `LAYOUT_MAX_LEFT` | `90` | 左栏最大宽度（0=不限制） |
| `LAYOUT_MIN_RIGHT` | `30` | 右栏最小宽度 |
| `LAYOUT_MAX_LINES` | `0` | 最大渲染行数（0=自动） |
| `LAYOUT_SAFE_PAD` | `0` | 底部安全边距 |
| `WIDGET_ORDER` | `cpu mem state gitclock` | 右侧监控组件顺序 |

**示例调整：**

```bash
# 猫娘区加宽
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set LAYOUT_LEFT_RATIO 0.72

# 只显示 CPU 和状态
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set WIDGET_ORDER "cpu state"
```

### 3️⃣ 进度条样式

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `BAR_TOTAL` | `10` | 进度条总段数 |
| `BAR_FILL` | `█` | 进度条已用字符 |
| `BAR_EMPTY` | `░` | 进度条空闲字符 |

**示例调整：**

```bash
# 更精细的进度条（20段）
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_TOTAL 20

# 修改进度条字符
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_FILL "■"
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set BAR_EMPTY "□"
```

### 4️⃣ 系统参数

| 参数 | 默认值 | 说明 |
|------|:------:|------|
| `POLL_INTERVAL` | `0.3` | 状态检测间隔（秒），越小响应越快但越耗电 |

---

## 预设方案

### 1. default — 标准模式
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset default
```
标准均衡布局，适合日常使用。

### 2. relaxed — 慢速省电
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset relaxed
```
检测间隔加长（1s），适合长时间挂机时省电。

### 3. fast — 快速响应
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset fast
```
状态切换响应更快（0.15s），适合演示或追求体验。

### 4. minimal — 极简布局
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset minimal
```
精简进度条（5段），适合小屏幕终端。

### 5. wide — 宽屏布局
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset wide
```
扩大猫娘区（72%），进度条更精细（15段），适合宽屏显示器。

### 6. narrow — 窄栏布局
```bash
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset narrow
```
缩窄猫娘区（50%），适合竖向分割的窄屏场景。

---

## 工作流示例

### 场景 A：调整猫娘区宽度

```bash
# 1. 查看当前布局配置
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh get LAYOUT_LEFT_RATIO
# → 输出: 0.62

# 2. 加宽到 0.72
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh set LAYOUT_LEFT_RATIO 0.72

# 3. 重启仪表盘生效
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh restart
```

### 场景 B：切换到宽屏模式并验证

```bash
# 1. 应用宽屏预设
bash $PROJECT/.claude/skills/catgirl-config/scripts/config-manager.sh preset wide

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

## 手绘像素帧素材管理

帧素材放在 `dashboard/frames/` 下，按状态分目录。每个目录一个 `frame.txt`：

```
dashboard/frames/
├── idle/frame.txt        ← 待机帧（Master 手绘）
├── thinking/frame.txt    ← 思考帧（Master 重点准备）
├── working/frame.txt     ← 工作帧
└── waiting/frame.txt     ← 等待帧
```

**查看现有帧素材：**
```bash
for s in idle thinking working waiting; do
  f="$PROJECT/dashboard/frames/$s/frame.txt"
  if [ -f "$f" ]; then
    lines=$(wc -l < "$f" | tr -d ' ')
    echo "$s: frame.txt ($lines 行) ✓"
  else
    echo "$s: 无素材"
  fi
done
```

> 详见像素画制作说明：`/Users/clstmleng/Projects/pixel-animation-format.md`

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
| `TEXT_FRAME_W` | 数字 | 文本帧宽度，如 `80` |
| `TEXT_FRAME_H` | 数字 | 文本帧高度，如 `40` |
| `LAYOUT_LEFT_RATIO` | 小数 | 左栏比例，如 `0.62` |
| `LAYOUT_MIN_LEFT` | 数字 | 左栏最小宽，如 `60` |
| `LAYOUT_MAX_LEFT` | 数字 | 左栏最大宽，如 `90` |
| `LAYOUT_MIN_RIGHT` | 数字 | 右栏最小宽，如 `30` |
| `LAYOUT_MAX_LINES` | 数字 | 最大行数，如 `0` |
| `LAYOUT_SAFE_PAD` | 数字 | 安全边距，如 `0` |
| `WIDGET_ORDER` | 字符串 | 组件顺序，如 `"cpu mem state gitclock"` |
| `BAR_TOTAL` | 数字 | 进度条分段数，如 `10` |
| `BAR_FILL` | 字符 | 进度条已用，如 `█` |
| `BAR_EMPTY` | 字符 | 进度条空闲，如 `░` |
| `POLL_INTERVAL` | 小数 | 检测间隔秒数，如 `0.3` |
