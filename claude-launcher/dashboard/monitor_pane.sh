#!/opt/homebrew/bin/bash
# ============================================================================
# 📊 右窗格：系统监控
# 独立运行在 tmux 右窗格（黄金比例 62%），只显示系统状态喵～
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

export TERM="${TERM:-xterm-256color}"

# ── 状态检测 ──────────────────────────────────────────────────────────

detect_state() {
    if [ -f "$STATE_SIGNAL_FILE" ]; then
        local signal
        signal=$(cat "$STATE_SIGNAL_FILE" 2>/dev/null | tr -d ' \n')
        if [ -n "$signal" ]; then
            case "$signal" in
                thinking|working|waiting|idle) echo "$signal"; return ;;
            esac
        fi
    fi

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

# ── 系统监控 ──────────────────────────────────────────────────────────

get_cpu_usage() {
    if command -v ps &>/dev/null; then
        local total cpu_count
        total=$(ps -A -o %cpu= 2>/dev/null | awk '{s+=$1} END {printf "%.0f", s}')
        cpu_count=$(sysctl -n hw.ncpu 2>/dev/null || echo 4)
        echo $((total / cpu_count))
    else
        echo "0"
    fi
}

get_mem_usage() {
    if command -v vm_stat &>/dev/null; then
        local page_size mem_total pages_used mem_used
        page_size=$(sysctl -n hw.pagesize 2>/dev/null || echo 16384)
        mem_total=$(sysctl -n hw.memsize 2>/dev/null || echo 8589934592)
        pages_used=$(vm_stat | awk '/Pages active/ {print $3}' | tr -d '.')
        mem_used=$((pages_used * page_size))
        echo $((mem_used * 100 / mem_total))
    else
        echo "0"
    fi
}

get_git_branch() {
    local cwd
    cwd=$(tmux display-message -p '#{pane_current_path}' -t "${SESSION_NAME:-claude-catgirl}:claude.1" 2>/dev/null)
    if [ -n "$cwd" ] && [ -d "$cwd/.git" ]; then
        (cd "$cwd" && git rev-parse --abbrev-ref HEAD 2>/dev/null) || echo "-"
    else
        (cd "$PROJECT_ROOT" && git rev-parse --abbrev-ref HEAD 2>/dev/null) || echo "-"
    fi
}

# ── UI 辅助 ───────────────────────────────────────────────────────────

make_bar() {
    local val=$1 total=$BAR_TOTAL
    [ "$val" -lt 0 ] && val=0; [ "$val" -gt 100 ] && val=100
    local filled=$((val * total / 100)) empty=$((total - filled))
    local bar=""
    for ((i=0; i<filled; i++)); do bar+="$BAR_FILL"; done
    for ((i=0; i<empty; i++)); do bar+="$BAR_EMPTY"; done
    echo "$bar"
}

state_emoji() {
    case "$1" in thinking) echo "🤔" ;; working)  echo "🔧" ;; waiting)  echo "⏳" ;; idle)     echo "💤" ;; *) echo "❓" ;; esac
}

state_text() {
    case "$1" in thinking) echo "思考中..." ;; working)  echo "工作中..." ;; waiting)  echo "等待确认" ;; idle)     echo "待机中..." ;; *) echo "未知状态" ;; esac
}

# ── 监控渲染 ──────────────────────────────────────────────────────────

render_monitor() {
    local state="$1"
    local cpu mem branch now
    cpu=$(get_cpu_usage)
    mem=$(get_mem_usage)
    branch=$(get_git_branch)
    now=$(date "+%H:%M:%S")

    local cpu_bar; cpu_bar=$(make_bar "$cpu")
    local mem_bar; mem_bar=$(make_bar "$mem")

    clear
    echo ""
    echo "  📊 系统监控"
    echo "  ──────────"
    echo ""
    echo "  CPU  ${cpu_bar}  ${cpu}%"
    echo "  MEM  ${mem_bar}  ${mem}%"
    echo "  STA  $(state_emoji "$state") $(state_text "$state")"
    echo "  GIT  🌿 ${branch}  🕐${now}"
    echo ""
    echo "  窗格使用 tmux 原生分割"
    echo "  左栏 38% · 右栏 62%"
}

# ── 主循环 ────────────────────────────────────────────────────────────

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    local state="$DEFAULT_STATE"
    local prev_state=""

    sleep 0.5

    while true; do
        local new_state; new_state=$(detect_state)
        [ "$new_state" != "$state" ] && state="$new_state"

        # 每 1 秒刷新一次（不用每次检测动画帧，省钱喵～）
        render_monitor "$state"
        sleep 1
    done
}

main_loop
