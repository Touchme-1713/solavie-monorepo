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

# ── Git 信息 ────────────────────────────────────────────────────

get_git_branch() {
    git rev-parse --abbrev-ref HEAD 2>/dev/null || echo ""
}

get_git_modified() {
    local n
    n=$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')
    [ "$n" -gt 0 ] && echo "✚${n}" || echo ""
}

get_git_last_commit() {
    git log --oneline -1 2>/dev/null || echo ""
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

    # 检查 pane2 当前进程
    local pane2_cmd
    pane2_cmd=$(tmux display-message -t "${SESSION_NAME}:claude.2" -p '#{pane_current_command}' 2>/dev/null)

    if [ "$pane2_cmd" = "ssh" ]; then
        # SSH 连接中 — 尝试从 pane 标题匹配远程设备
        local pane_title
        pane_title=$(tmux display-message -t "${SESSION_NAME}:claude.2" -p '#{pane_title}' 2>/dev/null)

        # 在 REMOTE_DEVICES 中查找匹配
        for entry in "${REMOTE_DEVICES[@]}"; do
            local dev_name="${entry%%|*}"
            local dev_user dev_ip dev_port dev_shell
            dev_ip=$(echo "$entry" | cut -d'|' -f3)
            dev_user=$(echo "$entry" | cut -d'|' -f2)
            dev_port=$(echo "$entry" | cut -d'|' -f4)
            dev_shell=$(echo "$entry" | cut -d'|' -f5)

            # 通过 IP 或设备名匹配 pane 标题
            if [[ "$pane_title" == *"${dev_ip}"* ]] || [[ "$pane_title" == *"${dev_name}"* ]]; then
                echo "💻 ${dev_name}(${dev_ip}): ${dev_shell}"
                return
            fi
        done

        # 未匹配到已知设备 — 显示原始标题
        [ -n "$pane_title" ] && echo "💻 SSH→${pane_title}" || echo "💻 SSH 已连接"
    else
        echo "💻 ${local_host}(${local_shell})"
    fi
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
    token_str="$(format_number "$total_output") tok  ← 上轮 +$(format_number "$last_output")"

    local branch modified last_commit elapsed
    branch=$(get_git_branch)
    modified=$(get_git_modified)
    last_commit=$(get_git_last_commit)
    elapsed=$(get_elapsed_time)
    local term_status nas_mount
    term_status=$(get_terminal_info)
    nas_mount=$(get_nas_mount)

    # ── 颜色 ──
    local RST='\033[0m'   CYAN='\033[36m'   PURPLE='\033[35m'
    local YELLOW='\033[33m'   BLUE='\033[34m'   GRAY='\033[90m'

    # ── 批量构建输出（2行紧凑版，每项固定宽度对齐） ──
    # 回行首 + 清光标到末尾（\033[H\033[J），然后逐行写，一次性输出
    local out

    # 补齐辅助：用 Python 计算显示宽度，追加空格到目标宽度
    # 每行4项，各间隔3空格：每项宽 = (pane_w - 9) / 4
    local item_w=$(( (pane_w - 9) / 4 ))
    [ "$item_w" -lt 15 ] && item_w=15
    pad_item() {
        local s="$1" w="$2"
        python3 -c "
import sys
s = sys.argv[1]
w = int(sys.argv[2])
# 显示宽度：区分 ASCII / 制表符号 / 方块元素 / emoji 和 CJK
# ░█ (0x2500-0x25FF) 在终端中只占 1 列 ← (0x2190) 也是 1 列
# 其余非 ASCII（emoji、中文等）占 2 列
disp = 0
i = 0
while i < len(s):
    cp = ord(s[i])
    if cp == 0x200d:        # ZWJ 连接符，跳过它和下一个字符
        i += 2
        continue
    if cp <= 0x7e:          # ASCII
        disp += 1
    elif 0x2190 <= cp <= 0x21ff:  # 箭头 ← 等 - 1 列
        disp += 1
    elif 0x2500 <= cp <= 0x25ff:  # 制表和方块元素 ░█▌ - 1 列
        disp += 1
    elif 0x2000 <= cp <= 0x27bf:  # 其他特殊符号 - 大部分1列
        disp += 1
    else:                           # emoji U+1Fxxx+, 中文 CJK - 2 列
        disp += 2
    i += 1
pad = max(0, w - disp)
sys.stdout.write(s + ' ' * pad)
" "$s" "$w"
    }

    # 第1行：💻 CPU | 💾 MEM | 👩‍💻 状态 | ⏱ 计时
    local item1 item2 item3 item4
    # 百分比右对齐固定3字符宽，确保数字不随进度条移动
    pct1="$(printf '%3s' "${cpu}%")"
    pct2="$(printf '%3s' "${mem}%")"
    item1="💻 CPU ${cpu_bar} ${pct1}"
    item2="💾 MEM ${mem_bar} ${pct2}"
    item3="${state_ico} ${state_txt}"
    item4="⏱ ${elapsed}"

    printf -v out \
        '\033[H\033[J%b%s   %b%s   %b%s   %b%s%b\n' \
        "$CYAN" "$(pad_item "$item1" "$item_w")" \
        "$PURPLE" "$(pad_item "$item2" "$item_w")" \
        "$YELLOW" "$(pad_item "$item3" "$item_w")" \
        "$GRAY" "$(pad_item "$item4" "$item_w")" "$RST"

    # 第2行：📊 Token | 💻 终端 | 📂 NAS挂载 | 🌱 Git / 📝 提交
    local line2=''
    # Slot 1-2：Token + 终端（始终显示）
    printf -v line2 '%s   %s' "$(pad_item "📊 ${token_str}" "$item_w")" "$(pad_item "$term_status" "$item_w")"
    # Slot 3：NAS 挂载（如果有），否则 Git 分支
    if [ -n "$nas_mount" ]; then
        printf -v line2 '%s   %s' "$line2" "$(pad_item "$nas_mount" "$item_w")"
        # Git 分支挪到 Slot 4（如果有）
        if [ -n "$branch" ]; then
            printf -v line2 '%s   %s' "$line2" "$(pad_item "🌱 ${branch} ${modified}" "$item_w")"
        elif [ -n "$last_commit" ]; then
            printf -v line2 '%s   %s' "$line2" "$(pad_item "📝 ${last_commit}" "$item_w")"
        fi
    else
        # 无 NAS：Git 分支放 Slot 3
        if [ -n "$branch" ]; then
            printf -v line2 '%s   %s' "$line2" "$(pad_item "🌱 ${branch} ${modified}" "$item_w")"
        fi
        # Commit 放 Slot 4
        if [ -n "$last_commit" ]; then
            printf -v line2 '%s   %s' "$line2" "$(pad_item "📝 ${last_commit}" "$item_w")"
        fi
    fi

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
