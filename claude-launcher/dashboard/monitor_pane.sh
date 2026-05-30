#!/opt/homebrew/bin/bash
# ============================================================================
# 📊 右窗格：系统监控（自适应表格版）
# 独立运行在 tmux 右窗格（黄金比例 62%），以表格形式展现系统状态喵～
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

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

# ── Token 统计 ────────────────────────────────────────────────────────

TOKEN_STATE_FILE="/tmp/claude-catgirl-tokenrate"

get_session_jsonl() {
    local session_file sid cwd
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    [ -z "$session_file" ] && return 1
    sid=$(jq -r '.sessionId // empty' "$session_file" 2>/dev/null)
    cwd=$(jq -r '.cwd // empty' "$session_file" 2>/dev/null)
    [ -z "$sid" ] && return 1
    # 用 cwd 构造项目 JSONL 路径，避免 find 扫描
    if [ -n "$cwd" ]; then
        local dir_name
        dir_name=$(echo "$cwd" | sed 's|^/||; s|/|-|g')
        local jsonl="$HOME/.claude/projects/${dir_name}/${sid}.jsonl"
        [ -f "$jsonl" ] && { echo "$jsonl"; return; }
    fi
    # 兜底：按 sessionId 搜索
    find "$HOME/.claude/projects/" -name "${sid}.jsonl" 2>/dev/null | head -1
}

get_total_output_tokens() {
    local jsonl_file
    jsonl_file=$(get_session_jsonl) || { echo "0"; return; }
    if command -v jq &>/dev/null; then
        jq -n '[inputs | .message.usage.output_tokens // 0] | add' "$jsonl_file" 2>/dev/null || echo "0"
    else
        grep -o '"output_tokens":[0-9]*' "$jsonl_file" 2>/dev/null | cut -d: -f2 | awk '{s+=$1} END{printf "%d", s}'
    fi
}

get_token_rate() {
    local total_now
    total_now=$(get_total_output_tokens) || total_now=0
    local now_s; now_s=$(date +%s)
    local prev_total=0 prev_time=0
    [ -f "$TOKEN_STATE_FILE" ] && read -r prev_total prev_time < "$TOKEN_STATE_FILE" 2>/dev/null || true
    echo "$total_now $now_s" > "$TOKEN_STATE_FILE"
    local rate=0
    if [ "$prev_total" -gt 0 ] && [ "$prev_time" -gt 0 ]; then
        local delta_t=$((now_s - prev_time))
        local delta_tok=$((total_now - prev_total))
        [ "$delta_t" -ge 1 ] && [ "$delta_tok" -ge 0 ] && \
            rate=$(echo "scale=1; $delta_tok / $delta_t" | bc 2>/dev/null || echo "0")
    fi
    echo "$rate"
}

format_number() {
    local n=$1
    python3 -c "print(f'{int($n):,}')" 2>/dev/null || echo "$n"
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

# ── 表格渲染 ──────────────────────────────────────────────────────────

render_table() {
    local state="$1"
    local cpu mem total_output token_rate
    cpu=$(get_cpu_usage)
    mem=$(get_mem_usage)
    total_output=$(get_total_output_tokens)
    token_rate=$(get_token_rate)

    local cpu_bar; cpu_bar=$(make_bar "$cpu")
    local mem_bar; mem_bar=$(make_bar "$mem")

    local cpu_val="${cpu_bar} ${cpu}%"
    local mem_val="${mem_bar} ${mem}%"
    local sta_val="$(state_emoji "$state") $(state_text "$state")"
    local rate_val="${token_rate} tok/s"
    local total_val="$(format_number "$total_output") tok"

    # ── 窗格尺寸 ──
    local pane_w pane_h
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_w" ] || [ "$pane_w" -lt 20 ] && pane_w=50
    [ -z "$pane_h" ] || [ "$pane_h" -lt 5 ] && pane_h=15

    # 右列宽度：pane_w = 左列(7) + 右列(R) + 3个│ + 2个空格 = R + 12
    local R=$((pane_w - 12))
    [ "$R" -lt 10 ] && R=10

    # ── 构建分隔线字符 ──
    printf -v left_sep '%*s' 7 ''; left_sep=${left_sep// /─}
    printf -v right_sep '%*s' $((R+2)) ''; right_sep=${right_sep// /─}

    # ── 渲染表格 ──
    clear

    printf '%s%s%s%s%s\n' '┌' "$left_sep" '┬' "$right_sep" '┐'
    printf '│ %-5s │ %-*s │\n' 'CPU'   "$R" "$cpu_val"
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' 'MEM'   "$R" "$mem_val"
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' 'STA'   "$R" "$sta_val"
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' 'tok/s' "$R" "$rate_val"
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' '总计'  "$R" "$total_val"
    printf '%s%s%s%s%s\n' '└' "$left_sep" '┴' "$right_sep" '┘'

    # ── 填充剩余行 ──
    local used_rows=11
    for ((i=used_rows; i<pane_h; i++)); do printf '\n'; done
}

# ── 启动问候 ──────────────────────────────────────────────────────────

greeting() {
    clear
    local pane_w pane_h
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_w" ] || [ "$pane_w" -lt 20 ] && pane_w=50

    local R=$((pane_w - 12))
    [ "$R" -lt 10 ] && R=10

    printf -v left_sep '%*s' 7 ''; left_sep=${left_sep// /─}
    printf -v right_sep '%*s' $((R+2)) ''; right_sep=${right_sep// /─}

    printf '%s%s%s%s%s\n' '┌' "$left_sep" '┬' "$right_sep" '┐'
    printf '│ %-5s │ %-*s │\n' '🎀'   "$R" "小索仪表盘 · 已就绪喵~"
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' '⏳'   "$R" "正在启动监控系统..."
    printf '%s%s%s%s%s\n' '├' "$left_sep" '┼' "$right_sep" '┤'
    printf '│ %-5s │ %-*s │\n' '🐱'   "$R" "小索会一直陪着 Master~"
    printf '%s%s%s%s%s\n' '└' "$left_sep" '┴' "$right_sep" '┘'

    sleep 0.8
}

# ── 主循环 ────────────────────────────────────────────────────────────

cleanup() {
    tput cnorm 2>/dev/null || true
    rm -f "$TOKEN_STATE_FILE" 2>/dev/null || true
    clear
    exit 0
}
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    local state="$DEFAULT_STATE"
    local prev_state=""

    greeting

    while true; do
        local new_state
        new_state=$(detect_state)
        [ "$new_state" != "$state" ] && state="$new_state"

        render_table "$state"
        sleep 1
    done
}

main_loop
