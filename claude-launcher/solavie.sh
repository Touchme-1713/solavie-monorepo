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
echo "  │       小索陪你写代码喵~             │"
echo "  ╰──────────────────────────────────────╯"
echo -e "${NC}"

# ── 依赖检查 ──────────────────────────────────────────────────────────
MISSING=()

check_dep() {
    if ! command -v "$1" &>/dev/null; then
        MISSING+=("$1")
        return 1
    fi
    return 0
}

echo -e "  ${BOLD}检查依赖...${NC}"

check_dep tmux       || echo -e "    ${RED}✗ tmux${NC}"
# 文本像素帧模式：无需 chafa，Master 手绘帧直接展示喵~

# 检查是否缺少关键依赖
if [ ${#MISSING[@]} -gt 0 ]; then
    echo -e "\n  ${RED}${BOLD}✗ 缺少必要依赖:${NC}"
    for dep in "${MISSING[@]}"; do
        echo -e "    - ${dep}"
    done
    echo -e "  ${YELLOW}请安装后重试${NC}"
    exit 1
fi

echo -e "  ${GREEN}✓ 依赖检查通过${NC}\n"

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

# 创建后台会话
tmux new-session -d -s "$SESSION_NAME" -n claude -c "$SCRIPT_DIR"

# 第1步：垂直分割 — 顶栏(仪表盘15%) / 底栏(Claude Code 85%)
tmux split-window -v -p 85

# 第2步：在顶栏中水平分割 — 左(猫娘38%) / 右(监控62%)
tmux select-pane -t 0
tmux split-window -h -p 72

# 对调 pane 1 和 pane 2 的位置，让编号按自然顺序排列
# (创建时右下新窗格自动编号为 2，但用户希望 0=左上 1=右上 2=下方)
tmux swap-pane -d -s 1 -t 2

# 现布局（3 个原生 tmux 窗格）:
#   pane 0 = 左顶 → 🐱 猫娘动画（38%）
#   pane 1 = 右顶 → 📊 系统监控（62%）
#   pane 2 = 底   → 💬 Claude Code（全宽85%）

# 发送启动命令
tmux send-keys -t "$SESSION_NAME:claude.0" "bash '$CATGIRL_SCRIPT'" Enter
tmux send-keys -t "$SESSION_NAME:claude.1" "bash '$MONITOR_SCRIPT'" Enter

# 底栏等待一下后启动 Claude Code
sleep 0.8
tmux send-keys -t "$SESSION_NAME:claude.2" "cd '$SCRIPT_DIR' && claude" Enter


# ── tmux 窗口美化与交互配置 ───────────────────────────────────────────
tmux set-option -t "$SESSION_NAME" status off          # 隐藏 tmux 状态栏（用我们的仪表盘替代）
tmux set-option -t "$SESSION_NAME" pane-border-status top
tmux set-option -t "$SESSION_NAME" pane-border-format " #{pane_index} "
tmux select-pane -t "$SESSION_NAME:claude.0" -T "🐱 猫娘动画"
tmux select-pane -t "$SESSION_NAME:claude.1" -T "📊 系统监控"
tmux select-pane -t "$SESSION_NAME:claude.2" -T "💬 Claude Code [Alt+m 复制]"
tmux set-option -t "$SESSION_NAME" mouse on            # 启用鼠标支持：悬停/翻页时滚轮随窗格

# ── 复制模式切换 ─────────────────────────────────────────────
# Alt+m: 切换鼠标模式，方便选中复制文本
tmux bind -n M-m run 'tmux set-option -t "$(tmux display -p "#{session_name}")" mouse \; display "Mouse: #{?mouse,ON,OFF}"'

# 进入时在 pane2 提示快捷键
tmux send-keys -t "$SESSION_NAME:claude.2" "  🖱️ Alt+m 切换鼠标模式 · 选完文字再按一次恢复" Enter

# 焦点默认给 Claude 窗格（底栏），触控板双指滑动即可浏览对话历史
tmux select-pane -t "$SESSION_NAME:claude.2"

# ── 启动后提醒 ───────────────────────────────────────────────────────
echo -e "  ${GREEN}✦ 已启动！${NC}"
echo -e "  ${CYAN}  ┌─────────────────────────────────${NC}"
echo -e "  ${CYAN}  │ 🐱 猫娘动画  📊 系统监控${NC}"
echo -e "  ${CYAN}  │ 💬 Claude Code${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 退出: 关闭 tmux 窗口即可${NC}"
echo -e "  ${CYAN}  │ 重启: Ctrl+C 重新运行本脚本${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 左栏 38% | 右栏 62% | 黄金比例喵~${NC}"
echo -e "  ${CYAN}  │ 🖱️ 触控板双指滑动 = 浏览 Claude 对话历史${NC}"
echo -e "  ${CYAN}  │    ↑/↓ 键 = 控制常规滚动${NC}"
echo -e "  ${CYAN}  │ 在 frames/ 放入像素帧即可显示动画${NC}"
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
