#!/bin/bash
# ============================================================================
# 📐 仪表盘布局自适应脚本
# 由 tmux window-resized 钩子调用，按 config.sh 的百分比动态重算各窗格尺寸喵～
# 接收参数: resize-layout.sh [width] [height]
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# ── 获取当前窗口尺寸 ──────────────────────────────────────────────────
# 优先使用传入参数（from tmux hook），兜底自己查
if [ -n "$1" ] && [ -n "$2" ]; then
    W=$1; H=$2
else
    read -r W H <<< "$(tmux display -p '#{window_width} #{window_height}' 2>/dev/null)"
fi
W=${W:-80}; H=${H:-24}

# ── 计算各窗格目标尺寸 ──────────────────────────────────────────────

# 底栏 Claude Code (pane2) —— 占 LAYOUT_BOTTOM_PCT% 总高
bot_rows=$((H * LAYOUT_BOTTOM_PCT / 100))
top_rows=$((H - bot_rows))

# 最小安全边界
[ "$top_rows" -lt 6 ] && top_rows=6 && bot_rows=$((H - 6))
[ "$bot_rows" -lt 8 ] && bot_rows=8 && top_rows=$((H - 8))

# 猫娘左栏 (pane0) —— 占 LAYOUT_P0_PCT% 总宽
p0_cols=$((W * LAYOUT_P0_PCT / 100))
[ "$p0_cols" -lt "$LAYOUT_MIN_LEFT" ] && p0_cols=$LAYOUT_MIN_LEFT

# Mac状态 (pane1) —— 占顶栏的 P1_TOP_PCT% 纵高
p1_rows=$((top_rows * P1_TOP_PCT / 100))
[ "$p1_rows" -lt 2 ] && p1_rows=2

# ── 变化检测：±1 行以内跳过，防止 resize 循环 ──────────────────────
abs_diff() { [ "$1" -gt "$2" ] && echo "$(( $1 - $2 ))" || echo "$(( $2 - $1 ))"; }

cur_bot=$(tmux display -t 2 -p '#{pane_height}' 2>/dev/null) || cur_bot=0
cur_p0=$( tmux display -t 0 -p '#{pane_width}'  2>/dev/null) || cur_p0=0
cur_p1=$( tmux display -t 1 -p '#{pane_height}'  2>/dev/null) || cur_p1=0

need_resize=false
[ "$(abs_diff "$cur_bot" "$bot_rows")" -gt 1 ] && need_resize=true
[ "$(abs_diff "$cur_p0" "$p0_cols")"   -gt 1 ] && need_resize=true
[ "$(abs_diff "$cur_p1" "$p1_rows")"   -gt 1 ] && need_resize=true

$need_resize || exit 0

# ── 应用 resize（从大到小，避免中间态干扰） ─────────────────────────
# pane 索引:
#   0 = 猫娘像素帧（顶左）
#   1 = Mac 状态（顶右上）
#   2 = Claude Code（底栏全宽）
#   3 = zsh 终端（顶右下，自动填充）

# 1) 主竖直分割：底栏高度
tmux resize-pane -t 2 -y "$bot_rows" 2>/dev/null || true

# 2) 顶栏水平分割：左栏宽度
tmux resize-pane -t 0 -x "$p0_cols"  2>/dev/null || true

# 3) 右栏竖直分割：Mac状态高度
tmux resize-pane -t 1 -y "$p1_rows"  2>/dev/null || true

exit 0
