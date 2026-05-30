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
DASHBOARD_SCRIPT="$PROJECT_DIR/dashboard/dashboard.sh"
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

# 兼容 bash 3.2（macOS 默认）：转小写
to_lower() {
    echo "$1" | tr '[:upper:]' '[:lower:]'
}

# 从 config.sh 中提取变量值（跨平台兼容，不用 grep -P）
# 用法: extract_val <文件名> <正则模式>
extract_val() {
    local file="$1"
    local pattern="$2"
    # macOS sed 提取匹配后的值
    sed -n "s/${pattern}/\1/p" "$file" 2>/dev/null | head -1
}

# 提取引号内的值: KEY="VALUE"   (# 注释也吃掉)
extract_quoted() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\"\(.*\)\".*/\1/p" "$file" 2>/dev/null | head -1
}

# 提取无引号的值: KEY=VALUE    (# 注释也吃掉)
extract_raw() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\([^\"#]*\).*/\1/p" "$file" 2>/dev/null | head -1 | tr -d ' '
}

# 提取数值: KEY=123    (# 注释也吃掉)
extract_num() {
    local file="$1"
    local key="$2"
    sed -n "s/^${key}=\([0-9.]*\).*/\1/p" "$file" 2>/dev/null | head -1
}

# ── 配置值读取 ────────────────────────────────────────────────────────

# 从 config.sh 中读取某个变量的值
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

# 读取 ANIM_CONFIG[state] 的值（带 # 注释也处理）
read_anim_config() {
    local state="$1"
    local file="$CONFIG_FILE"
    local raw
    # 匹配 ANIM_CONFIG[idle]="..."
    raw=$(sed -n "s/^ANIM_CONFIG\[${state}\]=\"\(.*\)\".*/\1/p" "$file" 2>/dev/null | head -1)
    # 去掉行尾的 # 注释
    echo "$raw" | sed 's/[[:space:]]*#.*$//' | sed 's/[[:space:]]*$//'
}

# 解析动画配置字段: "frames:3;speed:2.0;mode:ping-pong"
parse_anim_field() {
    local config="$1"
    local field="$2"
    # 匹配 field:value; 或 field:value 结尾，去掉尾部空格和注释
    local val
    val=$(echo "$config" | sed "s/.*${field}:\([^;]*\).*/\1/")
    echo "$val" | sed 's/[[:space:]]*#.*$//' | sed 's/[[:space:]]*$//'
}

# ── 配置值写入 ────────────────────────────────────────────────────────

# 修改 config.sh 中的某个变量值
write_config() {
    local key="$1"
    local value="$2"
    local file="$CONFIG_FILE"

    # 备份
    cp "$file" "$file.bak" 2>/dev/null

    case "$key" in
        CHAFA_SIZE)
            sed -i '' "s/^CHAFA_SIZE=\".*\"/CHAFA_SIZE=\"${value}\"/" "$file"
            ;;
        LEFT_COL_WIDTH)
            sed -i '' "s/^LEFT_COL_WIDTH=[0-9]*/LEFT_COL_WIDTH=${value}/" "$file"
            ;;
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
        ANIM_*)
            local state="${key#ANIM_}"
            state=$(to_lower "$state")
            # 匹配 ANIM_CONFIG[状态]="..."
            sed -i '' "s/^ANIM_CONFIG\[${state}\]=\"[^\"]*\"/ANIM_CONFIG[${state}]=\"${value}\"/" "$file"
            ;;
        *)
            echo -e "${RED}✗ 未知配置项: ${key}${NC}"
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
    [ ! -f "$DASHBOARD_SCRIPT" ] && { echo -e "${RED}✗ 缺少 dashboard.sh${NC}"; errors=$((errors+1)); }

    # 检查必要变量
    for var in CHAFA_SIZE LEFT_COL_WIDTH BAR_TOTAL; do
        val=$(read_config_val "$var")
        [ -z "$val" ] && { echo -e "${RED}✗ ${var} 未设置${NC}"; errors=$((errors+1)); }
    done

    # 检查动画配置
    for state in idle thinking working waiting; do
        config=$(read_anim_config "$state")
        [ -z "$config" ] && { echo -e "${YELLOW}⚠ ANIM_CONFIG[${state}] 未设置${NC}"; errors=$((errors+1)); }
    done

    # 检查 frames 目录（macOS bash 3.2 用 declare 代替 local）
    for state in idle thinking working waiting; do
        dir="$PROJECT_DIR/dashboard/frames/$state"
        if [ -d "$dir" ]; then
            count=0
            count=$(ls "$dir"/*.png 2>/dev/null | wc -l | tr -d ' ')
            echo -e "  ${GREEN}✓ frames/${state}/  (${count} 帧)${NC}"
        else
            echo -e "  ${YELLOW}⚠ frames/${state}/  (空，使用文字 fallback)${NC}"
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
            write_config "ANIM_idle" "frames:3;speed:2.0;mode:ping-pong"
            write_config "ANIM_thinking" "frames:4;speed:0.5;mode:ping-pong"
            write_config "ANIM_working" "frames:2;speed:0.2;mode:loop"
            write_config "ANIM_waiting" "frames:2;speed:0.8;mode:ping-pong"
            write_config "LEFT_COL_WIDTH" "32"
            write_config "POLL_INTERVAL" "0.3"
            echo -e "${GREEN}✓ 已应用默认预设${NC}"
            ;;
        relaxed|慢速)
            write_config "ANIM_idle" "frames:3;speed:3.0;mode:ping-pong"
            write_config "ANIM_thinking" "frames:4;speed:1.0;mode:ping-pong"
            write_config "ANIM_working" "frames:2;speed:0.5;mode:loop"
            write_config "ANIM_waiting" "frames:2;speed:1.5;mode:ping-pong"
            write_config "POLL_INTERVAL" "1.0"
            echo -e "${GREEN}✓ 已应用慢速/省电预设${NC}"
            ;;
        fast|快速)
            write_config "ANIM_idle" "frames:2;speed:1.0;mode:ping-pong"
            write_config "ANIM_thinking" "frames:4;speed:0.3;mode:ping-pong"
            write_config "ANIM_working" "frames:2;speed:0.1;mode:loop"
            write_config "ANIM_waiting" "frames:2;speed:0.5;mode:ping-pong"
            write_config "POLL_INTERVAL" "0.15"
            echo -e "${GREEN}✓ 已应用快速模式${NC}"
            ;;
        minimal|极简)
            write_config "LEFT_COL_WIDTH" "20"
            write_config "BAR_TOTAL" "5"
            echo -e "${GREEN}✓ 已应用极简布局${NC}"
            ;;
        wide|宽屏)
            write_config "LEFT_COL_WIDTH" "40"
            write_config "BAR_TOTAL" "15"
            echo -e "${GREEN}✓ 已应用宽屏布局${NC}"
            ;;
        *)
            echo -e "${RED}✗ 未知预设: ${preset}${NC}"
            echo -e "  可用预设: default, relaxed, fast, minimal, wide"
            return 1
            ;;
    esac
    return 0
}

# ── 仪表盘控制 ────────────────────────────────────────────────────────

restart_dashboard() {
    echo -e "${YELLOW}重启仪表盘...${NC}"

    # 检查 tmux 会话状态
    if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
        # 重启顶栏的仪表盘
        tmux send-keys -t "$SESSION_NAME:claude.0" "C-c" Enter
        sleep 1
        tmux send-keys -t "$SESSION_NAME:claude.0" "bash '$DASHBOARD_SCRIPT'" Enter
        echo -e "${GREEN}✓ 仪表盘已重启${NC}"
    else
        echo -e "${YELLOW}⚠ 仪表盘未在运行，启动方式:${NC}"
        echo "  bash '$LAUNCHER_SCRIPT'"
    fi
}

check_status() {
    echo -e "${BOLD}🐱 猫娘仪表盘状态${NC}"
    echo ""

    # tmux 会话
    if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
        echo -e "  ${GREEN}✓ tmux 会话: 运行中${NC}"
        # 检查各窗格
        local pane0_cmd=$(tmux list-panes -t "$SESSION_NAME:claude" -F '#{pane_index} #{pane_current_command}' 2>/dev/null)
        echo "  ${pane0_cmd}" | while read line; do
            echo "    窗格: $line"
        done
    else
        echo -e "  ${YELLOW}⚠ tmux 会话: 未运行${NC}"
    fi

    # 信号文件
    if [ -f "/tmp/claude-catgirl-state" ]; then
        local state=$(cat /tmp/claude-catgirl-state 2>/dev/null)
        echo -e "  ${GREEN}✓ 状态信号: ${state}${NC}"
    else
        echo -e "  ${YELLOW}⚠ 状态信号: 无 (仪表盘未运行或钩子未安装)${NC}"
    fi

    # Claude 进程
    local pid=$(pgrep -f "claude" 2>/dev/null | head -1)
    if [ -n "$pid" ]; then
        local cpu=$(ps -p "$pid" -o %cpu= 2>/dev/null | tr -d ' ' | cut -d. -f1)
        local mem=$(ps -p "$pid" -o %mem= 2>/dev/null | tr -d ' ' | cut -d. -f1)
        echo -e "  ${GREEN}✓ Claude 进程: PID ${pid} (CPU: ${cpu:-0}%, MEM: ${mem:-0}%)${NC}"
    else
        echo -e "  ${YELLOW}⚠ Claude 进程: 未运行${NC}"
    fi

    # 帧素材统计
    echo ""
    echo -e "${BOLD}🎞️ 帧素材统计${NC}"
    for state in idle thinking working waiting; do
        local dir="$PROJECT_DIR/dashboard/frames/$state"
        if [ -d "$dir" ]; then
            local count=$(ls "$dir"/*.png 2>/dev/null | wc -l | tr -d ' ')
            echo -e "  ${state}: ${count} 帧"
        else
            echo -e "  ${state}: (无目录)"
        fi
    done
}

# ── 列表 ──────────────────────────────────────────────────────────────

list_all() {
    echo -e "${BOLD}${CYAN}==============================${NC}"
    echo -e "${BOLD}${CYAN}  🐱 猫娘仪表盘配置一览${NC}"
    echo -e "${BOLD}${CYAN}==============================${NC}"
    echo ""

    # 渲染配置
    echo -e "${BOLD}── 渲染配置 ──${NC}"
    echo "  CHAFA_SIZE       = $(read_config_val CHAFA_SIZE)"
    echo "  LEFT_COL_WIDTH   = $(read_config_val LEFT_COL_WIDTH)"
    echo "  BAR_TOTAL        = $(read_config_val BAR_TOTAL)"
    echo "  BAR_FILL         = $(read_config_val BAR_FILL)"
    echo "  BAR_EMPTY        = $(read_config_val BAR_EMPTY)"
    echo ""

    # 动画配置
    echo -e "${BOLD}── 动画配置 ──${NC}"
    for state in idle thinking working waiting; do
        config=$(read_anim_config "$state")
        frames=$(parse_anim_field "$config" "frames")
        speed=$(parse_anim_field "$config" "speed")
        mode=$(parse_anim_field "$config" "mode")
        printf "  %-10s  帧数: %s  速度: %ss  模式: %s\n" "${state}:" "${frames:-?}" "${speed:-?}" "${mode:-?}"
    done
    echo ""

    # 系统配置
    echo -e "${BOLD}── 系统配置 ──${NC}"
    echo "  POLL_INTERVAL     = $(read_config_val POLL_INTERVAL)"
    echo "  STATE_SIGNAL_FILE = $(read_config_val STATE_SIGNAL_FILE)"
    echo "  DEFAULT_STATE     = $(read_config_val DEFAULT_STATE)"
    echo ""

    # 状态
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
            echo "可用配置项: CHAFA_SIZE LEFT_COL_WIDTH BAR_TOTAL BAR_FILL BAR_EMPTY"
            echo "          POLL_INTERVAL STATE_SIGNAL_FILE DEFAULT_STATE"
            echo "          ANIM_idle ANIM_thinking ANIM_working ANIM_waiting"
        else
            key="$2"
            case "$key" in
                ANIM_*) echo "$(read_anim_config "$(echo "$key" | sed 's/ANIM_//' | tr '[:upper:]' '[:lower:]')")" ;;
                *) echo "$(read_config_val "$key")" ;;
            esac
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
            echo "    default  - 默认配置"
            echo "    relaxed  - 慢速/省电模式"
            echo "    fast     - 快速响应模式"
            echo "    minimal  - 极简布局"
            echo "    wide     - 宽屏布局"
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
        echo "  default  → 标准模式 (3/4/2/2帧, 正常速度)"
        echo "  relaxed  → 慢速模式 (省电, 更长间隔)"
        echo "  fast     → 快速响应 (更流畅的动画)"
        echo "  minimal  → 极简布局 (更小的猫娘区)"
        echo "  wide     → 宽屏布局 (更大的猫娘区)"
        echo ""
        echo -e "${BOLD}示例:${NC}"
        echo "  $(basename "$0") set ANIM_thinking \"frames:6;speed:0.3;mode:ping-pong\""
        echo "  $(basename "$0") preset fast"
        echo "  $(basename "$0") validate"
        echo "  $(basename "$0") restart"
        ;;
esac
