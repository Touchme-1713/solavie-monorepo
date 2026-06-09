#!/bin/bash
# ============================================================================
# 🚀 Claude Catgirl Launcher v1.0
# 一键启动 tmux 仪表盘 + Claude Code
# 顶栏: 猫娘像素动画（左）+ 系统状态监控（右）
# 底栏: Claude Code
# ============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SESSION_NAME="claude-catgirl"
CATGIRL_SCRIPT="$SCRIPT_DIR/dashboard/catgirl_pane.sh"
MONITOR_SCRIPT="$SCRIPT_DIR/dashboard/monitor_pane.sh"

# ── 颜色 ──────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${CYAN}${BOLD}"
echo "  ╭──────────────────────────────────────╮"
echo "  │   🐱 Claude Catgirl Launcher v1.0   │"
echo "  │       薇儿陪你写代码喵~             │"
echo "  ╰──────────────────────────────────────╯"
echo -e "${NC}"

# ── 依赖检查 ──────────────────────────────────────────────────────────

echo -e "  ${BOLD}检查依赖...${NC}"

if ! command -v tmux &>/dev/null; then
    echo -e "  ${RED}${BOLD}✗ 缺少 tmux!${NC}"
    echo -e "  ${YELLOW}请安装 tmux: brew install tmux${NC}"
    exit 1
fi

echo -e "  ${GREEN}✓ tmux 已安装${NC}"
echo -e "  ${CYAN}  ✦ 文本像素帧模式（无需 chafa）${NC}\n"

# ── 清理旧会话 ───────────────────────────────────────────────────────
tmux has-session -t "$SESSION_NAME" 2>/dev/null && {
    echo -e "  ${YELLOW}⚠ 发现已有会话 '${SESSION_NAME}'，正在关闭...${NC}"
    tmux kill-session -t "$SESSION_NAME"
    sleep 0.3
}

# ── 确保 frames 目录存在 ─────────────────────────────────────────────
mkdir -p "$SCRIPT_DIR/dashboard/frames"

# ── 确保新脚本可执行 ─────────────────────────────────────────────
chmod +x "$CATGIRL_SCRIPT" "$MONITOR_SCRIPT" 2>/dev/null || true

# ── 创建 tmux 会话 ───────────────────────────────────────────────────
echo -e "  ${GREEN}✦ 启动 tmux 会话...${NC}"

# ── 动态计算布局 ──────────────────────────────────────────────────
# 加载配置（两个布局参数：LAYOUT_BOTTOM_PCT, LAYOUT_P0_PCT）
source "$SCRIPT_DIR/dashboard/config.sh" >/dev/null 2>&1 || true

# 布局参数兜底（config.sh 可能加载失败）
LAYOUT_MIN_LEFT="${LAYOUT_MIN_LEFT:-30}"
LAYOUT_MIN_RIGHT="${LAYOUT_MIN_RIGHT:-60}"

# 获取终端行列数
read -r term_h term_w <<< "$(stty size 2>/dev/null)"
term_w=${term_w:-120}
term_h=${term_h:-40}

# 竖直分割：pane2（Claude Code）垂直占比由 config.sh 控制
bot_pct="${LAYOUT_BOTTOM_PCT:-66}"
bot_rows=$((term_h * bot_pct / 100))
top_rows=$((term_h - bot_rows))
# 防止顶栏被挤没（超小终端兜底）
[ "$top_rows" -lt 6 ] && top_rows=6 && bot_rows=$((term_h - 6))

# 水平分割（顶栏内部）：pane0 按 LAYOUT_P0_PCT% 分配，pane1 自适应填满
p0_pct="${LAYOUT_P0_PCT:-35}"
p0_cols=$((term_w * p0_pct / 100))
[ "$p0_cols" -lt "$LAYOUT_MIN_LEFT" ] && p0_cols=$LAYOUT_MIN_LEFT
right_cols=$((term_w - p0_cols))
[ "$right_cols" -lt "$LAYOUT_MIN_RIGHT" ] && right_cols=$LAYOUT_MIN_RIGHT
right_pct=$((right_cols * 100 / term_w))

echo -e "  ${GREEN}  ○ 顶栏 ${top_rows}行 × pane0 ${p0_cols}列 (${p0_pct}%) | 底栏 ${bot_rows}行 (${bot_pct}%)${NC}"

# 创建后台会话
tmux new-session -d -s "$SESSION_NAME" -n claude -c "$SCRIPT_DIR" -x "$term_w" -y "$term_h"

# 第1步：竖直分割 — 顶栏(pane0+pane1 仪表盘 ~1/3) / 底栏(pane2 Claude Code ~2/3)
#   底栏固定 ${bot_pct}%，顶栏自适应 ${top_rows}行（猫娘像素帧自动适配高度）
tmux split-window -v -p $bot_pct

# 第2步：顶栏水平分割 — 左(pane0 文本帧) / 右(pane1 自适应填满)
tmux select-pane -t 0
tmux split-window -h -p $right_pct

# 对调 pane 1 和 pane 2 的位置，让编号按自然顺序排列
tmux swap-pane -d -s 1 -t 2

# ── 第3步：pane1 纵向分割 — 上(pane1a Mac状态) / 下(pane1b 预留) ──
p1b_pct=$((100 - P1_TOP_PCT))
tmux select-pane -t 1
tmux split-window -v -p $p1b_pct

# pane2 = 原生 zsh 终端，pane3 = Claude Code（底栏），不执行对调
# （split 后新窗格自然落在 index 2，底栏推到 index 3）

# 布局（4 个原生 tmux 窗格）:
#   pane 0 = 顶左      → 🐱 猫娘像素帧（${p0_cols}ch）
#   pane 1 = 顶右上    → 💻 Mac 状态（2 行紧凑版）
#   pane 2 = 顶右下    → 💬 原生 zsh 终端
#   pane 3 = 底        → 🤖 Claude Code（全宽 ${bot_rows} 行 ≈ ${bot_pct}%）

# 发送启动命令
tmux send-keys -t "$SESSION_NAME:claude.0" "bash '$CATGIRL_SCRIPT'" Enter
tmux send-keys -t "$SESSION_NAME:claude.1" "bash '$MONITOR_SCRIPT'" Enter
tmux send-keys -t "$SESSION_NAME:claude.2" "bash '$SCRIPT_DIR/dashboard/terminal_guard.sh'" Enter

# ── 注册 window-resized 钩子：窗口缩放时动态调整窗格比例 ─────────────
# 每次终端缩放（如全屏/非全屏切换、窗口拖拽）自动按 config.sh 百分比重算
RESIZE_HOOK_SCRIPT="$SCRIPT_DIR/dashboard/resize-layout.sh"
tmux set-hook -t "$SESSION_NAME" window-resized "run-shell \"bash $RESIZE_HOOK_SCRIPT #{window_width} #{window_height}\""

# 底栏等待一下后启动 Claude Code
sleep 0.8
tmux send-keys -t "$SESSION_NAME:claude.3" "cd '$SCRIPT_DIR' && claude" Enter
sleep 3                                                                                                                                                                           
tmux send-keys -t "$SESSION_NAME:claude.3" "摸摸头" Enter

# ── tmux 窗口美化与交互配置 ───────────────────────────────────────────
tmux set-option -t "$SESSION_NAME" status off          # 隐藏 tmux 状态栏（用我们的仪表盘替代）
tmux set-option -t "$SESSION_NAME" window-style "bg=#141D29"  # 深沉夜色终端背景喵~
tmux set-option -t "$SESSION_NAME" pane-border-status top
tmux set-option -t "$SESSION_NAME" pane-border-format " #{pane_index} "
tmux select-pane -t "$SESSION_NAME:claude.0" -T "🐱 猫娘动画"
tmux select-pane -t "$SESSION_NAME:claude.1" -T "💻 Mac 状态"
tmux select-pane -t "$SESSION_NAME:claude.2" -T "⏳ 第二部分"
tmux select-pane -t "$SESSION_NAME:claude.3" -T "💬 Claude Code"
tmux set-option -t "$SESSION_NAME" mouse on            # 启用鼠标支持：悬停/翻页时滚轮随窗格

# F12: 仅在 pane 2/3 中切换 mouse 模式，方便选中复制文字
tmux bind -n F12 run '
  pane_idx=$(tmux display -p "#{pane_index}")
  if [ "$pane_idx" = "2" ] || [ "$pane_idx" = "3" ]; then
    tmux set-option -t "$(tmux display -p "#{session_name}")" mouse
    tmux display "Mouse: #{?mouse,ON,OFF}"
  else
    tmux display-message "⚠️ F12 只在 pane 2/3 可用喵~"
  fi
'

# 焦点默认给 Claude 窗格（底栏），触控板双指滑动即可浏览对话历史
tmux select-pane -t "$SESSION_NAME:claude.3"

# ── 启动后提醒 ───────────────────────────────────────────────────────
echo -e "  ${GREEN}✦ 已启动！${NC}"
echo -e "  ${CYAN}  ┌─────────────────────────────────${NC}"
echo -e "  ${CYAN}  │ 🐱 猫娘动画  💻 Mac状态${NC}"
echo -e "  ${CYAN}  │ ⏳ 第二部分${NC}"
	echo -e "  ${CYAN}  │ 💬 Claude Code${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 退出: 关闭 tmux 窗口即可${NC}"
echo -e "  ${CYAN}  │ 重启: Ctrl+C 重新运行本脚本${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 🖱️ 触控板双指滑动 = 浏览 Claude 对话历史${NC}"
echo -e "  ${CYAN}  │ ✦ Master 手绘文本像素帧模式${NC}"
echo -e "  ${CYAN}  └─────────────────────────────────${NC}"
echo ""

# ── 信号处理 ─────────────────────────────────────────────────────────
cleanup() {
    echo -e "\n  ${YELLOW}正在关闭...${NC}"
    tmux kill-session -t "$SESSION_NAME" 2>/dev/null || true
    echo -e "  ${GREEN}已退出。下次运行 ./claude-launcher.sh 即可重启${NC}"
}
trap cleanup EXIT INT TERM

# ── 附加到会话 ───────────────────────────────────────────────────────
tmux attach-session -t "$SESSION_NAME"
