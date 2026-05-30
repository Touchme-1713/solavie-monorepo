#!/opt/homebrew/bin/bash
# ============================================================================
# 🐱 左窗格：猫娘像素动画
# 独立运行在 tmux 左窗格（黄金比例 38%），只画猫娘，不管别的喵～
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

mkdir -p "$FRAME_DIR"

export TERM="${TERM:-xterm-256color}"

# ── 状态检测 ──────────────────────────────────────────────────────────

detect_state() {
    # 优先级1: 钩子信号文件
    if [ -f "$STATE_SIGNAL_FILE" ]; then
        local signal
        signal=$(cat "$STATE_SIGNAL_FILE" 2>/dev/null | tr -d ' \n')
        if [ -n "$signal" ]; then
            case "$signal" in
                thinking|working|waiting|idle) echo "$signal"; return ;;
            esac
        fi
    fi

    # 优先级2: Claude session JSON
    local session_file
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    if [ -n "$session_file" ] && [ -f "$session_file" ]; then
        local status=""
        if command -v jq &>/dev/null; then
            status=$(jq -r '.status // "idle"' "$session_file" 2>/dev/null)
        else
            status=$(grep -o '"status":"[^"]*"' "$session_file" 2>/dev/null | head -1 | cut -d'"' -f4)
        fi
        if [ "$status" = "busy" ]; then
            local pid cpu
            pid=$(pgrep -f "claude" 2>/dev/null | head -1)
            if [ -n "$pid" ] && [ "$pid" != "$$" ]; then
                cpu=$(ps -p "$pid" -o %cpu= 2>/dev/null | tr -d ' ' | cut -d. -f1)
                [ -n "$cpu" ] && [ "$cpu" -gt 30 ] 2>/dev/null && echo "thinking" || echo "working"
            else
                echo "working"
            fi
        else
            echo "idle"
        fi
    else
        echo "$DEFAULT_STATE"
    fi
}

# ── 配置解析 ──────────────────────────────────────────────────────────

get_config_val() {
    local state="$1" key="$2"
    local config="${ANIM_CONFIG[$state]:-${ANIM_CONFIG[$DEFAULT_STATE]}}"
    local IFS=';'
    for pair in $config; do
        local k="${pair%%:*}"
        local v="${pair#*:}"
        [ "$k" = "$key" ] && { echo "$v"; return; }
    done
}

# ── 帧计算 ────────────────────────────────────────────────────────────

next_frame_num() {
    local state="$1" current="$2" dir="$3"
    local count mode
    count=$(get_config_val "$state" "frames")
    mode=$(get_config_val "$state" "mode")

    case "$mode" in
        ping-pong)
            if [ "$dir" = "forward" ]; then
                if [ "$current" -ge "$count" ]; then
                    echo "$((current - 1))"; echo "backward"
                else
                    echo "$((current + 1))"; echo "forward"
                fi
            else
                if [ "$current" -le 1 ]; then
                    echo "$((current + 1))"; echo "forward"
                else
                    echo "$((current - 1))"; echo "backward"
                fi
            fi
            ;;
        loop)
            echo "$((current % count + 1))"; echo "forward"
            ;;
    esac
}

# ── 猫娘渲染 ──────────────────────────────────────────────────────────

state_emoji() {
    case "$1" in thinking) echo "🤔" ;; working)  echo "🔧" ;; waiting)  echo "⏳" ;; idle)     echo "💤" ;; *) echo "❓" ;; esac
}

state_text() {
    case "$1" in thinking) echo "思考中..." ;; working)  echo "工作中..." ;; waiting)  echo "等待确认" ;; idle)     echo "待机中..." ;; *) echo "未知状态" ;; esac
}

render_frame() {
    local state="$1" frame="$2"
    local png; png=$(printf "%s/%s/%02d.png" "$FRAME_DIR" "$state" "$frame")

    # ── 有 PNG 且 chafa 可用 → 按配置尺寸居中渲染 ──
    if [ -f "$png" ] && command -v chafa &>/dev/null; then
        clear
        local pane_w pane_h
        read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
        [ -z "$pane_w" ] || [ "$pane_w" -lt 10 ] && pane_w=30

        # 从 CHAFA_SIZE 解析固定渲染尺寸（如 "28x4"）
        local render_w="${CHAFA_SIZE%%x*}"
        local render_h="${CHAFA_SIZE##*x}"

        # 顶部留空 + 水平居中
        local pad_top=$(((pane_h - render_h) / 2))
        [ "$pad_top" -lt 0 ] && pad_top=0
        local pad_left=$(((pane_w - render_w) / 2))
        [ "$pad_left" -lt 0 ] && pad_left=0
        printf -v pad_str '%*s' "$pad_left" ''

        for ((i=0; i<pad_top; i++)); do echo; done
        local frame_line
        frame_line=$(chafa "${CHAFA_OPTS}" "$png" 2>/dev/null)
        while IFS= read -r line; do
            echo "${pad_str}${line}"
        done <<< "$frame_line"
        return
    fi

    # ── 无 PNG → 文字 fallback ──
    local emoji; emoji=$(state_emoji "$state")
    local text; text=$(state_text "$state")
    clear
    echo ""
    echo ""
    echo "     🐱 小索仪表盘"
    echo "     ─────────────"
    echo ""
    echo "     ${emoji} ${text}"
    echo ""
    echo "     📥 将像素帧 PNG"
    echo "     放入 frames/${state}/"
    echo "     即可显示动画"
    echo ""
    echo ""
    echo "  帧:${frame} | $(get_config_val "$state" "frames")帧"
    echo "  模式: $(get_config_val "$state" "mode")"
}

# ── 主循环 ────────────────────────────────────────────────────────────

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    local state="$DEFAULT_STATE" frame_num=1 direction="forward"
    local prev_state="" prev_frame=0

    sleep 0.5

    while true; do
        local new_state; new_state=$(detect_state)
        if [ "$new_state" != "$state" ]; then
            state="$new_state"; frame_num=1; direction="forward"
        fi

        if [ "$state" != "$prev_state" ] || [ "$frame_num" -ne "$prev_frame" ]; then
            render_frame "$state" "$frame_num"
            prev_state="$state"; prev_frame="$frame_num"
        fi

        local result; result=$(next_frame_num "$state" "$frame_num" "$direction")
        frame_num=$(echo "$result" | head -1)
        direction=$(echo "$result" | tail -1)

        local speed; speed=$(get_config_val "$state" "speed")
        [ -z "$speed" ] && speed=1.0
        sleep "$speed"
    done
}

main_loop
