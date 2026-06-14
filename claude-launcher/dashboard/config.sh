#!/bin/bash
# ============================================================================
# ⚙️ 薇儿仪表盘全局配置
# 修改这里的参数来调整动画、监控和显示效果
# ============================================================================

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRAME_DIR="$PROJECT_ROOT/dashboard/frames"

# ── tmux 会话名称（pane1/pane2 相互引用用） ──────────────────────────
SESSION_NAME="claude-catgirl"

# ── 像素帧尺寸 ──────────────────────────────────────────────────────
# Master 手绘的 Braille 像素帧尺寸（字符数：宽×高）
TEXT_FRAME_W=57
TEXT_FRAME_H=17

# ── 仪表盘布局 — 可调参数 ──────────────────────────────────────
# 通过这两个参数可快速调试窗格布局，改完重启仪表盘即可喵~
#
# 分区示意:
#   ┌──── pane0(猫娘像素画) ────┬── pane1(系统监控) ──┐  ← 顶栏
#   │  Master 手绘文本像素帧     │ CPU ██████░░ 50%   │     (100-bot)%
#   │ 居中展示                   │ 2行紧凑展示        │
#   │  ← LAYOUT_P0_PCT% →       │  ←─ P1_TOP_PCT% → │
#   ├────────────────────────────┼─────────────────────┤
#   │        pane2(原生 zsh 终端)       │  ← 顶栏余下
#   │                                  │
#   ├────────────────────────────────────────────────────┤
#   │              pane3(Claude Code)                    │  ← 底栏
#   │              LAYOUT_BOTTOM_PCT%                    │     (bot)%
#   └────────────────────────────────────────────────────┘
#
# pane2（底栏/Claude Code）在屏幕中的垂直占比（百分比）
# 范围建议: 50~85，值越大 Claude Code 区越大，默认 66
# 当前保存状态: 62%（181×53 终端下 33 行）
LAYOUT_BOTTOM_PCT=62

# pane0（猫娘像素画）在顶栏中的水平占比（百分比）
# pane1（系统监控）自动占满剩余 (100 - 此值)%
# 范围建议: 30~75，默认 62（适配 57px Braille 帧）
LAYOUT_P0_PCT=33

# 最小宽度兜底（字符数）— 太窄猫娘或监控会挤扁
LAYOUT_MIN_LEFT=30
LAYOUT_MIN_RIGHT=60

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

# ── 顶栏右侧窗格垂直分割 ──────────────────────────────────────────
# pane1（Mac状态）占右栏垂直百分比，pane2（zsh终端）占剩余
# 当前保存状态: 20%（顶栏 15 行中 pane1 占 3 行）
P1_TOP_PCT=20

# ── Solavie 显示版本号 ─────────────────────
# 从 claude-local-proxy/version.conf 读取（唯一真相源）
# 大版本手动标记（交互范式跃迁时 +1），小版本 = 总commit - BASELINE
_version_conf="$HOME/Projects/claude-local-proxy/version.conf"
if [ -f "$_version_conf" ]; then
    SOLAVIE_MAJOR=$(grep "^SOLAVIE_MAJOR=" "$_version_conf" 2>/dev/null | cut -d= -f2 | tr -d ' ')
    SOLAVIE_VERSION_BASELINE=$(grep "^SOLAVIE_VERSION_BASELINE=" "$_version_conf" 2>/dev/null | cut -d= -f2 | tr -d ' ')
fi
# 兜底
SOLAVIE_MAJOR="${SOLAVIE_MAJOR:-2}"
SOLAVIE_VERSION_BASELINE="${SOLAVIE_VERSION_BASELINE:-170}"
_cmt=$(cd "$PROJECT_ROOT" && git rev-list --count HEAD 2>/dev/null || echo "0")
SOLAVIE_MINOR=$((_cmt - SOLAVIE_VERSION_BASELINE))
[ "$SOLAVIE_MINOR" -lt 0 ] && SOLAVIE_MINOR=0
unset _cmt
SOLAVIE_DISPLAY_VERSION="V${SOLAVIE_MAJOR}.${SOLAVIE_MINOR}"

# ── LLM 服务商标签（自动检测） ──────────────────────────────
# 读取 ~/.claude/settings.json 中的模型配置
LLM_SERVER_LABEL="Claude"
_cfg="$HOME/.claude/settings.json"
if [ -f "$_cfg" ]; then
    _u=$(grep -o '"ANTHROPIC_BASE_URL": *"[^"]*"' "$_cfg" 2>/dev/null | head -1 | sed 's/.*"\([^"]*\)".*/\1/')
    _m=$(grep -o '"ANTHROPIC_MODEL": *"[^"]*"' "$_cfg" 2>/dev/null | head -1 | sed 's/.*"\([^"]*\)".*/\1/')
    [ -n "$_u" ] && _p=$(echo "$_u" | sed 's|.*//api\.\([^.]*\)\..*|\1|')
    [ -n "$_m" ] && _s=$(echo "$_m" | cut -d- -f2-)
    [ -n "$_p" ] && [ -n "$_s" ] && LLM_SERVER_LABEL="${_p}/${_s}"
fi
unset _cfg _u _m _p _s

# ── 远程设备配置 ──────────────────────────────────────────────────────────
source "$(dirname "${BASH_SOURCE[0]}")/remote-devices.sh"
