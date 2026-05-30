#!/bin/bash
# ============================================================================
# ⚙️ 小索仪表盘全局配置
# 修改这里的参数来调整动画、监控和显示效果
# ============================================================================

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRAME_DIR="$PROJECT_ROOT/dashboard/frames"

# ── 动画配置 ──────────────────────────────────────────────────────────
# 格式: "frames:<帧数>;speed:<秒/帧>;mode:<loop|ping-pong>"
#
#   loop       1→2→3→1→2→3→...         （重复动作）
#   ping-pong  1→2→3→2→1→2→3→...       （来回动作，推荐）
#
declare -A ANIM_CONFIG
ANIM_CONFIG[idle]="frames:3;speed:2.0;mode:ping-pong"       # 待机：悠哉晃
ANIM_CONFIG[thinking]="frames:4;speed:0.5;mode:ping-pong"    # 思考：快速动
ANIM_CONFIG[working]="frames:2;speed:0.5;mode:loop"          # 工作：正常的节奏
ANIM_CONFIG[waiting]="frames:2;speed:0.8;mode:ping-pong"     # 等待：慢悠悠

# ── Chafa 渲染参数（PNG → ANSI 字符画）───────────────────────────────
# --symbols=block  用半角块字符 █▄▀ 显示像素（最清晰的选项）
# --size=WxH       控制输出占用的终端列数和行数
#   W: 字符宽度（1字符=1列），H: 字符行数
#   推荐 W=28 H=4，示例 60×30px 内像素画可完整显示
CHAFA_SIZE="28x4"
CHAFA_OPTS="--symbols=block --size=${CHAFA_SIZE} --color-space=rgb --optimize=9"

# ── 仪表盘布局 — 紧凑左栏 0.28:0.72 ──────────────────────────────
# 左栏只装猫娘像素画（~28字符宽），右栏系统监控填满剩余
#
# 分区示意:
#   ┌─── 猫娘像素画区 ───┬────────── 可调节监控组件 ──────────────┐
#   │      /\_/\          │ CPU ██████░░░░ 50%                  │
#   │     (｡･ω･｡)ﾉ       │ MEM ███░░░░░░░ 30%                  │
#   │     (  )つ🎹        │ 🔧 工作中...                         │
#   │      U U            │ 🌿 main  🕐14:30                    │
#   │ ← 0.28 →│ ←              0.72                          → │
#   └─────────────────────┴──────────────────────────────────────┘
# 左栏（猫娘动画区）比例 — 紧凑布局，刚好装下像素画
LAYOUT_LEFT_RATIO=0.28

# 左栏最小宽度（字符数）— 太窄猫娘会挤扁
LAYOUT_MIN_LEFT=22

# 左栏最大宽度（字符数）— 防止宽屏浪费空间（0=不限制）
LAYOUT_MAX_LEFT=32

# 右栏最小宽度（字符数）
LAYOUT_MIN_RIGHT=25

# 最大渲染行数（0=不限制，自动适配窗格高度）
LAYOUT_MAX_LINES=0

# 安全边距行数（保留行，防止内容溢出到底部）
LAYOUT_SAFE_PAD=0

# ── 右侧监控组件配置 ──────────────────────────────────────────────
# 可用组件: cpu, mem, state, gitclock
# 空格分隔，按顺序从上到下显示
# 移除某个组件名即可隐藏它喵~
WIDGET_ORDER="cpu mem state gitclock"

# ── 状态检测配置 ──────────────────────────────────────────────────────
CLAUDE_SESSION_DIR="$HOME/.claude/sessions"     # Claude session JSON 路径
STATE_SIGNAL_FILE="/tmp/claude-catgirl-state"    # 钩子写入的状态信号文件
DEFAULT_STATE="idle"                             # 无状态时的默认值

# ── 进度条样式 ────────────────────────────────────────────────────────
BAR_TOTAL=10          # 进度条总段数
BAR_FILL="█"          # 已使用段字符
BAR_EMPTY="░"         # 未使用段字符

# ── 刷新速率配置 ──────────────────────────────────────────────────────
# 状态检测间隔（秒），越小响应越灵敏但 CPU 开销越大
POLL_INTERVAL=0.3
