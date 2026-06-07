#!/opt/homebrew/bin/bash
# ============================================================================
# 🌐 设备列表窗格（独立运行在 tmux 窗格中）
# 监视远程设备连接状态，实时显示在线/离线信息喵～
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# ── SSH ControlMaster 路径（与 ssh-warden/remote-mount.sh 一致） ──
CONTROL_PATH="$HOME/.ssh/cm-%r@%h:%p"
ENGAGE_FILE="/tmp/claude-remote-engaged.json"

export TERM="${TERM:-xterm-256color}"

# ── 设备列表显示 ──────────────────────────────────────────────────────────

get_device_list_display() {
    local GRAY='\033[90m' CYAN='\033[36m' GREEN='\033[32m'
    local YELLOW='\033[33m' RED='\033[31m' NC='\033[0m'
    local lines=""
    local total=${#REMOTE_DEVICES[@]}
    local online=0

    # 先统计在线设备数
    for entry in "${REMOTE_DEVICES[@]}"; do
        local name="${entry%%|*}"
        local user
        user=$(echo "$entry" | cut -d'|' -f2)
        local ip
        ip=$(echo "$entry" | cut -d'|' -f3)
        if ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null; then
            ((online++))
        fi
    done

    # 标题行
    if [ $total -eq 0 ]; then
        echo -e "${GRAY}📋 远程设备${NC}"
        echo -e "  ${GRAY}(未配置设备)${NC}"
        return
    fi

    lines+="━━━ ${GRAY}远程设备 (${online}/${total})${NC}"

    # 逐设备展示
    for entry in "${REMOTE_DEVICES[@]}"; do
        local name="${entry%%|*}"
        local user
        user=$(echo "$entry" | cut -d'|' -f2)
        local ip
        ip=$(echo "$entry" | cut -d'|' -f3)
        local type
        type=$(echo "$entry" | cut -d'|' -f7)
        type="${type:-nas}"

        local mount_point="$REMOTE_MOUNT_BASE/$name"

        # SSH 状态检查
        local ssh_ok=false
        ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null && ssh_ok=true

        local line="  ${CYAN}${name}${NC} (${ip})"

        if $ssh_ok; then
            line+="  ${GREEN}✅${NC}"

            if [ "$type" = "remote" ]; then
                # Remote 类型：远控状态
                if [ -f "$ENGAGE_FILE" ]; then
                    local engaged_device=""
                    if command -v jq &>/dev/null; then
                        engaged_device=$(jq -r '.device // ""' "$ENGAGE_FILE" 2>/dev/null)
                    else
                        engaged_device=$(grep -o '"device":"[^"]*"' "$ENGAGE_FILE" 2>/dev/null | cut -d'"' -f4)
                    fi
                    if [ "$engaged_device" = "$name" ]; then
                        line+="  ${YELLOW}🚀 远控中${NC}"
                    fi
                fi
            elif [ "$type" = "nas" ]; then
                # NAS 类型：挂载状态
                if mount | grep -qF "$mount_point" 2>/dev/null; then
                    line+="  ${GREEN}📁${NC}"
                else
                    line+="  ${RED}📁${NC}"
                fi
            fi
        else
            line+="  ${RED}❌${NC}"
        fi

        lines+="\n${line}"
    done

    echo -e "$lines"
}

# ── 窗格宽度自适应 ────────────────────────────────────────────────────

render_device_list() {
    local pane_h pane_w
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_w" ] || [ "$pane_w" -lt 20 ] && pane_w=50

    local device_lines
    device_lines=$(get_device_list_display)

    # 清屏并输出
    printf '\033[H\033[J%b\n' "$device_lines"

    # 填充剩余行
    local used_rows
    used_rows=$(printf '%b\n' "$device_lines" 2>/dev/null | wc -l | tr -d ' ')
    [ -z "$used_rows" ] && used_rows=2
    for ((i=used_rows; i<pane_h; i++)); do echo ""; done
}

# ── 主循环 ────────────────────────────────────────────────────────────

cleanup() {
    tput cnorm 2>/dev/null || true
    clear
    exit 0
}
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    while true; do
        render_device_list
        sleep 3
    done
}

main_loop
