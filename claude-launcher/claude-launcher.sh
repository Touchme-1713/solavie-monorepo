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
DASHBOARD_SCRIPT="$SCRIPT_DIR/dashboard/dashboard.sh"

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
check_dep chafa      || echo -e "    ${YELLOW}⚠ chafa (可选，安装后支持PNG像素画渲染)${NC}"

# chafa 可选，提醒安装
if ! command -v chafa &>/dev/null; then
    echo -e "  ${YELLOW}  → 建议安装 chafa: brew install chafa${NC}"
fi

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

# ── 确保 dashboard.sh 可执行 ─────────────────────────────────────────
chmod +x "$DASHBOARD_SCRIPT" 2>/dev/null || true

# ── 创建 tmux 会话 ───────────────────────────────────────────────────
echo -e "  ${GREEN}✦ 启动 tmux 会话...${NC}"

# 创建后台会话（指定工作目录，使 claude 能读取项目 CLAUDE.md）
tmux new-session -d -s "$SESSION_NAME" -n claude -c "$SCRIPT_DIR"

# 垂直分割: 上 = 仪表盘 (15%), 下 = Claude Code (85%)
tmux split-window -v -p 85

# 顶栏发送仪表盘命令
tmux send-keys -t "$SESSION_NAME:claude.0" "bash '$DASHBOARD_SCRIPT'" Enter

# 底栏等待一下后启动 Claude Code
sleep 0.8
# 切换到项目目录再启动，确保 CLAUDE.md 被加载
tmux send-keys -t "$SESSION_NAME:claude.1" "cd '$SCRIPT_DIR' && claude" Enter

# ── 启动 GUI 桌面窗口（后台） ──────────────────────────────────────
echo -e "  ${GREEN}✦ 启动 GUI 桌面窗口...${NC}"
python3 "$SCRIPT_DIR/dashboard_gui/main.py" &
GUI_PID=$!
echo -e "  ${GREEN}✓ GUI 已启动 (PID: $GUI_PID)${NC}\n"

# ── tmux 窗口美化与交互配置 ───────────────────────────────────────────
tmux set-option -t "$SESSION_NAME" status off          # 隐藏 tmux 状态栏（用我们的仪表盘替代）
tmux set-option -t "$SESSION_NAME" pane-border-status top
tmux set-option -t "$SESSION_NAME" pane-border-format " #{pane_index} "
tmux select-pane -t "$SESSION_NAME:claude.1" -T "Claude Code"
tmux select-pane -t "$SESSION_NAME:claude.0" -T "🐱 小索仪表盘"
tmux set-option -t "$SESSION_NAME" mouse on            # 启用鼠标支持：悬停/翻页时滚轮随窗格

# 焦点默认给 Claude 窗格（底栏），触控板双指滑动即可浏览对话历史
tmux select-pane -t "$SESSION_NAME:claude.1"

# ── 启动后提醒 ───────────────────────────────────────────────────────
echo -e "  ${GREEN}✦ 已启动！${NC}"
echo -e "  ${CYAN}  ┌─────────────────────────────────${NC}"
echo -e "  ${CYAN}  │ 顶栏: 猫娘动画 + 系统状态${NC}"
echo -e "  ${CYAN}  │ 底栏: Claude Code${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 退出: 关闭 tmux 窗口即可${NC}"
echo -e "  ${CYAN}  │ 重启: Ctrl+C 重新运行本脚本${NC}"
echo -e "  ${CYAN}  │${NC}"
echo -e "  ${CYAN}  │ 🖱️ 触控板双指滑动 = 浏览 Claude 对话历史${NC}"
echo -e "  ${CYAN}  │    ↑/↓ 键 = 控制常规滚动${NC}"
echo -e "  ${CYAN}  │ 提示: 在 dashboard/frames/ 放入像素帧${NC}"
echo -e "  ${CYAN}  │       PNG 文件即可显示猫娘动画${NC}"
echo -e "  ${CYAN}  └─────────────────────────────────${NC}"
echo ""

# ── 信号处理 ─────────────────────────────────────────────────────────
cleanup() {
    echo -e "\n  ${YELLOW}正在关闭...${NC}"
    tmux kill-session -t "$SESSION_NAME" 2>/dev/null || true
    # 关闭 GUI 桌面窗口
    if [ -n "$GUI_PID" ] && kill -0 "$GUI_PID" 2>/dev/null; then
        kill "$GUI_PID" 2>/dev/null || true
        echo -e "  ${GREEN}✓ GUI 已关闭${NC}"
    fi
    echo -e "  ${GREEN}已退出。下次运行 ./claude-launcher.sh 即可重启${NC}"
}
trap cleanup EXIT INT TERM

# ── 附加到会话 ───────────────────────────────────────────────────────
tmux attach-session -t "$SESSION_NAME"
