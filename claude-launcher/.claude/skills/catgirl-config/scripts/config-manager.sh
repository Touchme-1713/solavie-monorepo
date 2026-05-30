#!/bin/bash
# ============================================================================
# 🔧 猫娘仪表盘配置管理器
# 供 Claude Code Skill 调用的配置管理工具
# ============================================================================
# 用法:
#   config-manager.sh list             查看所有配置
#   config-manager.sh get <key>        查询某配置值
#   config-manager.sh set <key> <val>  修改配置值
#   config-manager.sh preset <name>    应用预设
#   config-manager.sh validate         验证配置完整性
#   config-manager.sh restart          重启仪表盘
#   config-manager.sh help             显示帮助
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PROJECT_DIR="$(cd "$SKILL_DIR/../../.." && pwd)"
CONFIG_FILE="$PROJECT_DIR/dashboard/config.sh"
CATGIRL_SCRIPT="$PROJECT_DIR/dashboard/catgirl_pane.sh"
MONITOR_SCRIPT="$PROJECT_DIR/dashboard/monitor_pane.sh"
LAUNCHER_SCRIPT="$PROJECT_DIR/claude-launcher.sh"
SESSION_NAME="${SESSION_NAME:-claude-catgirl}"

# ── 颜色 ──────────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ── 辅助 ──────────────────────────────────────────────────────────────

# 提取引号内的值: KEY="VALUE"
extract_quoted() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\"\(.*\)\".*/\1/p" "$file" 2>/dev/null | head -1
}

# 提取无引号的值: KEY=VALUE
extract_raw() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\([^\"#]*\).*/\1/p" "$file" 2>/dev/null | head -1 | tr -d ' '
}

# 提取数值: KEY=123
extract_num() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\([0-9.]*\).*/\1/p" "$file" 2>/dev/null | head -1
}

# ── 配置值读取 ────────────────────────────────────────────────────────

read_config_val() {
    local key="$1"
    local file="$CONFIG_FILE"

    # 优先尝试引号内的值
    local val
    val=$(extract_quoted "$file" "$key")
    [ -n "$val" ] && { echo "$val"; return; }

    # 再试无引号
    val=$(extract_raw "$file" "$key")
    [ -n "$val" ] && { echo "$val"; return; }

    # 最后试数字
    val=$(extract_num "$file" "$key")
    [ -n "$val" ] && { echo "$val"; return; }

    echo ""
}

# ── 配置值写入 ────────────────────────────────────────────────────────

write_config() {
    local key="$1"
    local value="$2"
    local file="$CONFIG_FILE"

    # 备份
    cp "$file" "$file.bak" 2>/dev/null

    case "$key" in
        BAR_TOTAL)
            sed -i '' "s/^BAR_TOTAL=[0-9]*/BAR_TOTAL=${value}/" "$file"
            ;;
        BAR_FILL)
            sed -i '' "s/^BAR_FILL=\"[^\"]*\"/BAR_FILL=\"${value}\"/" "$file"
            ;;
        BAR_EMPTY)
            sed -i '' "s/^BAR_EMPTY=\"[^\"]*\"/BAR_EMPTY=\"${value}\"/" "$file"
            ;;
        POLL_INTERVAL)
            sed -i '' "s/^POLL_INTERVAL=[0-9.]*/POLL_INTERVAL=${value}/" "$file"
            ;;
        TEXT_FRAME_W)
            sed -i '' "s/^TEXT_FRAME_W=[0-9]*/TEXT_FRAME_W=${value}/" "$file"
            ;;
        TEXT_FRAME_H)
            sed -i '' "s/^TEXT_FRAME_H=[0-9]*/TEXT_FRAME_H=${value}/" "$file"
            ;;
        LAYOUT_LEFT_RATIO)
            sed -i '' "s/^LAYOUT_LEFT_RATIO=[0-9.]*/LAYOUT_LEFT_RATIO=${value}/" "$file"
            ;;
        LAYOUT_MIN_LEFT)
            sed -i '' "s/^LAYOUT_MIN_LEFT=[0-9]*/LAYOUT_MIN_LEFT=${value}/" "$file"
            ;;
        LAYOUT_MAX_LEFT)
            sed -i '' "s/^LAYOUT_MAX_LEFT=[0-9]*/LAYOUT_MAX_LEFT=${value}/" "$file"
            ;;
        LAYOUT_MIN_RIGHT)
            sed -i '' "s/^LAYOUT_MIN_RIGHT=[0-9]*/LAYOUT_MIN_RIGHT=${value}/" "$file"
            ;;
        WIDGET_ORDER)
            sed -i '' "s/^WIDGET_ORDER=\"[^\"]*\"/WIDGET_ORDER=\"${value}\"/" "$file"
            ;;
        *)
            echo -e "${RED}✗ 未知配置项: ${key}${NC}"
            echo -e "  可用配置项: TEXT_FRAME_W TEXT_FRAME_H LAYOUT_LEFT_RATIO"
            echo -e "             LAYOUT_MIN_LEFT LAYOUT_MAX_LEFT LAYOUT_MIN_RIGHT"
            echo -e "             WIDGET_ORDER BAR_TOTAL BAR_FILL BAR_EMPTY POLL_INTERVAL"
            return 1
            ;;
    esac

    echo -e "${GREEN}✓ ${key} 已更新为: ${value}${NC}"
    return 0
}

# ── 验证 ──────────────────────────────────────────────────────────────

validate_config() {
    local errors=0

    echo -e "${BOLD}验证配置完整性...${NC}"

    # 检查文件是否存在
    [ ! -f "$CONFIG_FILE" ] && { echo -e "${RED}✗ 缺少 config.sh${NC}"; errors=$((errors+1)); }
    [ ! -f "$CATGIRL_SCRIPT" ] && { echo -e "${RED}✗ 缺少 catgirl_pane.sh${NC}"; errors=$((errors+1)); }

    # 检查必要变量
    for var in TEXT_FRAME_W TEXT_FRAME_H BAR_TOTAL POLL_INTERVAL; do
        val=$(read_config_val "$var")
        [ -z "$val" ] && { echo -e "${RED}✗ ${var} 未设置${NC}"; errors=$((errors+1)); }
    done

    # 检查 frames 目录
    for state in idle thinking working waiting; do
        dir="$PROJECT_DIR/dashboard/frames/$state"
        if [ -f "$dir/frame.txt" ]; then
            local lines=$(wc -l < "$dir/frame.txt" 2>/dev/null | tr -d ' ')
            echo -e "  ${GREEN}✓ frames/${state}/frame.txt (${lines} 行)${NC}"
        else
            echo -e "  ${YELLOW}⚠ frames/${state}/frame.txt 不存在（使用文字 fallback）${NC}"
        fi
    done

    # 检查依赖
    command -v tmux &>/dev/null || { echo -e "${YELLOW}⚠ tmux 未安装${NC}"; errors=$((errors+1)); }

    if [ $errors -eq 0 ]; then
        echo -e "${GREEN}✓ 配置完整，可以启动~${NC}"
    else
        echo -e "${YELLOW}⚠ 发现 ${errors} 个问题，建议修复${NC}"
    fi

    return $errors
}

# ── 预设 ──────────────────────────────────────────────────────────────

apply_preset() {
    local preset="$1"

    case "$preset" in
        default|normal)
            write_config "LAYOUT_LEFT_RATIO" "0.62"
            write_config "LAYOUT_MIN_LEFT" "60"
            write_config "LAYOUT_MAX_LEFT" "90"
            write_config "BAR_TOTAL" "10"
            write_config "POLL_INTERVAL" "0.3"
            echo -e "${GREEN}✓ 已应用默认布局预设${NC}"
            ;;
        relaxed|慢速)
            write_config "POLL_INTERVAL" "1.0"
            echo -e "${GREEN}✓ 已应用慢速/省电预设${NC}"
            ;;
        fast|快速)
            write_config "POLL_INTERVAL" "0.15"
            echo -e "${GREEN}✓ 已应用快速检测预设${NC}"
            ;;
        minimal|极简)
            write_config "BAR_TOTAL" "5"
            echo -e "${GREEN}✓ 已应用极简布局${NC}"
            ;;
        wide|宽屏)
            write_config "LAYOUT_LEFT_RATIO" "0.72"
            write_config "LAYOUT_MAX_LEFT" "110"
            write_config "BAR_TOTAL" "15"
            echo -e "${GREEN}✓ 已应用宽屏布局${NC}"
            ;;
        narrow|窄栏)
            write_config "LAYOUT_LEFT_RATIO" "0.50"
            write_config "LAYOUT_MIN_LEFT" "40"
            write_config "LAYOUT_MAX_LEFT" "65"
            echo -e "${GREEN}✓ 已应用窄栏布局${NC}"
            ;;
        *)
            echo -e "${RED}✗ 未知预设: ${preset}${NC}"
            echo -e "  可用预设: default, relaxed, fast, minimal, wide, narrow"
            return 1
            ;;
    esac
    return 0
}

# ── 仪表盘控制 ────────────────────────────────────────────────────────

restart_dashboard() {
    echo -e "${YELLOW}重启仪表盘...${NC}"

    if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
        tmux send-keys -t "$SESSION_NAME:claude.0" "C-c" Enter
        sleep 1
        tmux send-keys -t "$SESSION_NAME:claude.0" "bash '$CATGIRL_SCRIPT'" Enter
        tmux send-keys -t "$SESSION_NAME:claude.1" "C-c" Enter
        sleep 0.5
        tmux send-keys -t "$SESSION_NAME:claude.1" "bash '$MONITOR_SCRIPT'" Enter
        echo -e "${GREEN}✓ 仪表盘已重启${NC}"
    else
        echo -e "${YELLOW}⚠ 仪表盘未在运行，启动方式:${NC}"
        echo "  bash '$LAUNCHER_SCRIPT'"
    fi
}

check_status() {
    echo -e "${BOLD}🐱 猫娘仪表盘状态${NC}"
    echo ""

    if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
        echo -e "  ${GREEN}✓ tmux 会话: 运行中${NC}"
        local pane_info=$(tmux list-panes -t "$SESSION_NAME:claude" -F '#{pane_index} #{pane_current_command}' 2>/dev/null)
        echo "  ${pane_info}" | while read line; do
            echo "    窗格: $line"
        done
    else
        echo -e "  ${YELLOW}⚠ tmux 会话: 未运行${NC}"
    fi

    if [ -f "/tmp/claude-catgirl-state" ]; then
        local state=$(cat /tmp/claude-catgirl-state 2>/dev/null)
        echo -e "  ${GREEN}✓ 状态信号: ${state}${NC}"
    else
        echo -e "  ${YELLOW}⚠ 状态信号: 无（仪表盘未运行或钩子未安装）${NC}"
    fi

    local pid=$(pgrep -f "claude" 2>/dev/null | head -1)
    if [ -n "$pid" ]; then
        local cpu=$(ps -p "$pid" -o %cpu= 2>/dev/null | tr -d ' ' | cut -d. -f1)
        local mem=$(ps -p "$pid" -o %mem= 2>/dev/null | tr -d ' ' | cut -d. -f1)
        echo -e "  ${GREEN}✓ Claude 进程: PID ${pid} (CPU: ${cpu:-0}%, MEM: ${mem:-0}%)${NC}"
    else
        echo -e "  ${YELLOW}⚠ Claude 进程: 未运行${NC}"
    fi

    echo ""
    echo -e "${BOLD}🎞️ 帧素材状态${NC}"
    for state in idle thinking working waiting; do
        local dir="$PROJECT_DIR/dashboard/frames/$state"
        if [ -f "$dir/frame.txt" ]; then
            local lines=$(wc -l < "$dir/frame.txt" 2>/dev/null | tr -d ' ')
            echo -e "  ${state}: frame.txt (${lines} 行) ✓"
        else
            echo -e "  ${state}: （无 frame.txt，使用文字 fallback）"
        fi
    done
}

# ── 列表 ──────────────────────────────────────────────────────────────

list_all() {
    echo -e "${BOLD}${CYAN}==============================${NC}"
    echo -e "${BOLD}${CYAN}  🐱 猫娘仪表盘配置一览${NC}"
    echo -e "${BOLD}${CYAN}==============================${NC}"
    echo ""

    echo -e "${BOLD}── 帧尺寸配置 ──${NC}"
    echo "  TEXT_FRAME_W      = $(read_config_val TEXT_FRAME_W)"
    echo "  TEXT_FRAME_H      = $(read_config_val TEXT_FRAME_H)"
    echo ""

    echo -e "${BOLD}── 布局配置 ──${NC}"
    echo "  LAYOUT_LEFT_RATIO = $(read_config_val LAYOUT_LEFT_RATIO)"
    echo "  LAYOUT_MIN_LEFT   = $(read_config_val LAYOUT_MIN_LEFT)"
    echo "  LAYOUT_MAX_LEFT   = $(read_config_val LAYOUT_MAX_LEFT)"
    echo "  LAYOUT_MIN_RIGHT  = $(read_config_val LAYOUT_MIN_RIGHT)"
    echo "  LAYOUT_MAX_LINES  = $(read_config_val LAYOUT_MAX_LINES)"
    echo "  LAYOUT_SAFE_PAD   = $(read_config_val LAYOUT_SAFE_PAD)"
    echo "  WIDGET_ORDER      = \"$(read_config_val WIDGET_ORDER)\""
    echo ""

    echo -e "${BOLD}── 进度条样式 ──${NC}"
    echo "  BAR_TOTAL         = $(read_config_val BAR_TOTAL)"
    echo "  BAR_FILL          = \"$(read_config_val BAR_FILL)\""
    echo "  BAR_EMPTY         = \"$(read_config_val BAR_EMPTY)\""
    echo ""

    echo -e "${BOLD}── 系统配置 ──${NC}"
    echo "  POLL_INTERVAL     = $(read_config_val POLL_INTERVAL)"
    echo "  STATE_SIGNAL_FILE = $(read_config_val STATE_SIGNAL_FILE)"
    echo "  DEFAULT_STATE     = $(read_config_val DEFAULT_STATE)"
    echo ""

    echo -e "${BOLD}── 运行时状态 ──${NC}"
    check_status
}

# ── 主入口 ────────────────────────────────────────────────────────────

case "${1:-help}" in
    list|ls)
        list_all
        ;;
    get)
        if [ -z "$2" ]; then
            echo -e "${YELLOW}用法: $0 get <配置项>${NC}"
            echo "可用配置项: TEXT_FRAME_W TEXT_FRAME_H LAYOUT_LEFT_RATIO"
            echo "          LAYOUT_MIN_LEFT LAYOUT_MAX_LEFT LAYOUT_MIN_RIGHT"
            echo "          LAYOUT_MAX_LINES LAYOUT_SAFE_PAD WIDGET_ORDER"
            echo "          BAR_TOTAL BAR_FILL BAR_EMPTY POLL_INTERVAL"
            echo "          STATE_SIGNAL_FILE DEFAULT_STATE"
        else
            read_config_val "$2"
        fi
        ;;
    set)
        if [ -z "$2" ] || [ -z "$3" ]; then
            echo -e "${YELLOW}用法: $0 set <配置项> <值>${NC}"
            exit 1
        fi
        write_config "$2" "$3"
        ;;
    preset)
        if [ -z "$2" ]; then
            echo -e "${YELLOW}用法: $0 preset <预设名>${NC}"
            echo "  可用预设:"
            echo "    default  - 默认布局"
            echo "    relaxed  - 慢速/省电模式"
            echo "    fast     - 快速检测模式"
            echo "    minimal  - 极简进度条"
            echo "    wide     - 宽屏布局"
            echo "    narrow   - 窄栏布局"
        else
            apply_preset "$2"
        fi
        ;;
    validate|check)
        validate_config
        ;;
    restart)
        restart_dashboard
        ;;
    status)
        check_status
        ;;
    help|*)
        echo -e "${BOLD}🔧 猫娘仪表盘配置管理器${NC}"
        echo ""
        echo "用法:"
        echo "  $(basename "$0") list             查看所有配置"
        echo "  $(basename "$0") get <key>        查询某配置"
        echo "  $(basename "$0") set <key> <val>  修改配置"
        echo "  $(basename "$0") preset <name>    应用预设"
        echo "  $(basename "$0") validate         验证配置"
        echo "  $(basename "$0") restart          重启仪表盘"
        echo "  $(basename "$0") status           运行状态"
        echo "  $(basename "$0") help             显示帮助"
        echo ""
        echo -e "${BOLD}可用预设:${NC}"
        echo "  default  → 标准布局 (62%/60/90, 10段)"
        echo "  relaxed  → 慢速省电 (更长检测间隔)"
        echo "  fast     → 快速响应 (更短检测间隔)"
        echo "  minimal  → 极简进度条 (5段)"
        echo "  wide     → 宽屏布局 (72%/110, 15段)"
        echo "  narrow   → 窄栏布局 (50%/40/65)"
        echo ""
        echo -e "${BOLD}示例:${NC}"
        echo "  $(basename "$0") set BAR_TOTAL 15"
        echo "  $(basename "$0") preset wide"
        echo "  $(basename "$0") validate"
        echo "  $(basename "$0") restart"
        ;;
esac
