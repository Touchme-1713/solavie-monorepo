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

# ── 会话计时 ──────────────────────────────────────────────────────
SESSION_START_FILE="/tmp/claude-catgirl-session-start"

init_session_timer() {
    date +%s > "$SESSION_START_FILE"
}

get_elapsed_time() {
    local start now diff
    if [ -f "$SESSION_START_FILE" ]; then
        start=$(cat "$SESSION_START_FILE")
        now=$(date +%s)
        diff=$((now - start))
        printf '%dm' $((diff / 60))
    else
        echo "0m"
    fi
}

# ── Git 信息（保留供外部调用） ────────────────────────────────────

get_git_last_commit() {
    local msg
    msg=$(git -C "$PROJECT_ROOT" log --oneline -1 2>/dev/null) || { echo ""; return; }
    echo "${msg:0:22}"
}

# ── Token 统计 ────────────────────────────────────────────────────────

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
        jq -n '[inputs | .message.usage.output_tokens // 0] | add // 0' "$jsonl_file" 2>/dev/null || echo "0"
    else
        grep -o '"output_tokens":[0-9]*' "$jsonl_file" 2>/dev/null | cut -d: -f2 | awk '{s+=$1} END{printf "%d", s}'
    fi
}

get_last_output_tokens() {
    local jsonl_file
    jsonl_file=$(get_session_jsonl) || { echo "0"; return; }
    if command -v jq &>/dev/null; then
        jq -s 'last | .message.usage.output_tokens // 0' "$jsonl_file" 2>/dev/null || echo "0"
    else
        grep -o '"output_tokens":[0-9]*' "$jsonl_file" 2>/dev/null | tail -1 | cut -d: -f2 || echo "0"
    fi
}

format_number() {
    local n=$1
    python3 -c "print(f'{int($n):,}')" 2>/dev/null || echo "$n"
}

# ── UI 辅助 ───────────────────────────────────────────────────────────

make_bar() {
    local val=$1 total=$BAR_TOTAL
    [ "$val" -lt 0 ] && val=0; [ "$val" -gt 100 ] && val=100
    local filled=$((val * total / 100))
    # 先生成全空进度条，再替换前 N 个为已使用字符
    local bar=""
    for ((i=0; i<total; i++)); do bar+="$BAR_EMPTY"; done
    for ((i=0; i<filled; i++)); do bar="${bar/${BAR_EMPTY}/${BAR_FILL}}"; done
    echo "$bar"
}

state_emoji() {
    case "$1" in thinking) echo "🤔" ;; working)  echo "👩‍💻" ;; waiting)  echo "⏳" ;; idle)     echo "💤" ;; *) echo "❓" ;; esac
}

state_text() {
    case "$1" in thinking) echo "思考中..." ;; working)  echo "工作中..." ;; waiting)  echo "等待确认" ;; idle)     echo "待机中..." ;; *) echo "未知状态" ;; esac
}

# ── 远程连接状态 ──────────────────────────────────────────────────────────

get_terminal_info() {
    # 默认本地信息
    local local_host
    local_host=$(hostname -s 2>/dev/null || hostname 2>/dev/null || echo "localhost")
    local local_shell
    local_shell=$(basename "${SHELL:-zsh}" 2>/dev/null)

    # ── 检测 ssh-warden 信号文件（最高优先级） ──
    local warden_active="/tmp/ssh-warden-active"
    if [ -f "$warden_active" ]; then
        local remote_info
        remote_info=$(cat "$warden_active" 2>/dev/null)
        [ -n "$remote_info" ] && { echo "💻 ${remote_info}"; return; }
    fi

    # ── 用 pgrep 扫描系统里活跃的 SSH 连接 ──
    # 不管在哪个窗格起的 SSH（包括 ! 命令在后台跑的）都能抓到
    local ssh_target
    ssh_target=$(pgrep -f 'ssh.*@' 2>/dev/null | head -5 | while read -r pid; do
        ps -p "$pid" -o args= 2>/dev/null | grep -oE '[a-zA-Z0-9._-]+@[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | head -1
    done | head -1)
    if [ -n "$ssh_target" ]; then
        local ssh_user="${ssh_target%@*}"
        local ssh_ip="${ssh_target#*@}"
        for entry in "${REMOTE_DEVICES[@]}"; do
            local dev_name="${entry%%|*}"
            local dev_ip dev_shell
            dev_ip=$(echo "$entry" | cut -d'|' -f3)
            dev_shell=$(echo "$entry" | cut -d'|' -f5)
            if [ "$dev_ip" = "$ssh_ip" ]; then
                echo "💻 ${dev_name}(${dev_ip}): ${dev_shell}"
                return
            fi
        done
        # 匹配到 IP 但不在设备列表里也显示
        echo "💻 ${ssh_target}"
        return
    fi

    # ── 检查 pane2 当前进程（传统方式：直接在终端里 ssh） ──
    local pane2_cmd
    pane2_cmd=$(tmux display-message -t "${SESSION_NAME}:claude.2" -p '#{pane_current_command}' 2>/dev/null)

    if [ "$pane2_cmd" = "ssh" ]; then
        local pane_title
        pane_title=$(tmux display-message -t "${SESSION_NAME}:claude.2" -p '#{pane_title}' 2>/dev/null)

        for entry in "${REMOTE_DEVICES[@]}"; do
            local dev_name="${entry%%|*}"
            local dev_ip dev_shell
            dev_ip=$(echo "$entry" | cut -d'|' -f3)
            dev_shell=$(echo "$entry" | cut -d'|' -f5)

            if [[ "$pane_title" == *"${dev_ip}"* ]] || [[ "$pane_title" == *"${dev_name}"* ]]; then
                echo "💻 ${dev_name}(${dev_ip}): ${dev_shell}"
                return
            fi
        done

        [ -n "$pane_title" ] && echo "💻 SSH→${pane_title}" || echo "💻 SSH 已连接"
        return
    fi

    # ── 兜底：本机 ──
    echo "💻 ${local_host}(${local_shell})"
}

get_nas_mount() {
    for entry in "${REMOTE_DEVICES[@]}"; do
        local dev_type
        dev_type=$(echo "$entry" | awk -F'|' '{print $NF}')

        if [ "$dev_type" = "nas" ]; then
            local name="${entry%%|*}"
            local remote_path
            remote_path=$(echo "$entry" | cut -d'|' -f5)
            local mount_point="$REMOTE_MOUNT_BASE/$name"

            if mount | grep -qF "$mount_point" 2>/dev/null; then
                echo "📂 ${name} → ${remote_path}"
                return
            fi
        fi
    done
    echo ""
}

# ── 简约状态栏渲染 ──────────────────────────────────────────────────

render_minimal() {
    local state="$1"
    local cpu mem total_output last_output
    cpu=$(get_cpu_usage)
    mem=$(get_mem_usage)
    total_output=$(get_total_output_tokens)
    last_output=$(get_last_output_tokens)

    local pane_w pane_h
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_w" ] || [ "$pane_w" -lt 20 ] && pane_w=50
    [ -z "$pane_h" ] || [ "$pane_h" -lt 2 ] && pane_h=2

    # ── 数据准备 ──
    local cpu_bar mem_bar
    cpu_bar=$(make_bar "$cpu")
    mem_bar=$(make_bar "$mem")

    local state_ico state_txt
    state_ico=$(state_emoji "$state")
    state_txt=$(state_text "$state")

    local token_str
    token_str="$(format_number "$total_output")tok"

    local elapsed
    elapsed=$(get_elapsed_time)
    local term_status
    term_status=$(get_terminal_info)

    # ── 颜色 ──
    local RST='\033[0m'   CYAN='\033[36m'   PURPLE='\033[35m'
    local YELLOW='\033[33m'   BLUE='\033[34m'   GRAY='\033[90m'

    # ── 批量构建输出（2行紧凑版，每行固定宽度对齐） ──
    # 回行首 + 清光标到末尾（\033[H\033[J），然后逐行写，一次性输出
    local out

    # 补齐+截断辅助：用 Python 计算显示宽度，追加空格或截断到目标宽度
    # item_w1 为网格基准：第1行4列 / 第2行前2列共用
    local item_w1=$(( (pane_w - 9) / 4 ))
    [ "$item_w1" -lt 15 ] && item_w1=15
    pad_item() {
        local s="$1" w="$2"
        python3 -c "
	import sys
	s = sys.argv[1]; w = int(sys.argv[2])
	disp = 0
	for ch in s:
	    cp = ord(ch)
	    if cp == 0x200d: continue
	    if cp <= 0x7e or (0x2190 <= cp <= 0x27bf): disp += 1
	    else: disp += 2
	if disp <= w:
	    sys.stdout.write(s + ' ' * (w - disp))
	else:
	    res = ''; d = 0
	    for ch in s:
	        cp = ord(ch)
	        if cp == 0x200d: continue
	        wdt = 1 if (cp <= 0x7e or 0x2190 <= cp <= 0x27bf) else 2
	        if d + wdt + 1 > w:
	            res += '…'; break
	        res += ch; d += wdt
	    sys.stdout.write(res)
	" "$s" "$w"
    }

    # 第1行：🎀 版本 | 💾 内存 | 💻 CPU | ⏱ 计时
    local item1 item2 item3 item4
    pct1="$(printf '%3s' "${cpu}%")"
    pct2="$(printf '%3s' "${mem}%")"
    item1="🎀 ${SOLAVIE_DISPLAY_VERSION}"
    item2="💾 MEM ${mem_bar} ${pct2}"
    item3="🧠 SoC ${cpu_bar} ${pct1}"
    item4="⏱ ${elapsed}"

    printf -v out \
        '\033[H\033[J%b%s   %b%s   %b%s   %b%s%b\n' \
        "$CYAN" "$(pad_item "$item1" "$item_w1")" \
        "$PURPLE" "$(pad_item "$item2" "$item_w1")" \
        "$YELLOW" "$(pad_item "$item3" "$item_w1")" \
        "$GRAY" "$(pad_item "$item4" "$item_w1")" "$RST"

    # 第2行：🤖 模型 | 📊 Token | 💻 终端（对齐第1行列格）
    # 前 2 项用 item_w1 对齐第1行的第1、2列
    # 第 3 项跨第3+4列宽 (2*item_w1+3)，SSH 状态不再被截断
    printf -v line2 '%s   %s   %s' \
        "$(pad_item "🤖 ${LLM_SERVER_LABEL}" "$item_w1")" \
        "$(pad_item "📊 ${token_str}" "$item_w1")" \
        "$(pad_item "$term_status" "$((item_w1 * 2 + 3))")"

    out+="$line2"

    # ── 填充剩余行 ──
    for ((i=2; i<pane_h; i++)); do out+=$'\n'; done

    printf '%s' "$out"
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
    rm -f "$SESSION_START_FILE" 2>/dev/null || true
    clear
    exit 0
}
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    local state="$DEFAULT_STATE"
    local prev_state=""

    init_session_timer
    greeting

    while true; do
        local new_state
        new_state=$(detect_state)
        [ "$new_state" != "$state" ] && state="$new_state"

        render_minimal "$state"
        sleep 1
    done
}

main_loop
