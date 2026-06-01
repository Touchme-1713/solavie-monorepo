#!/opt/homebrew/bin/bash
# ============================================================================
# 📊 pane1a：Mac 本地状态 — 仪表盘右侧上半部分
# 3 行信息喵～ CPU/MEM/网速/会话时间 | 模型/Token/Claude版本 | Solavie版本
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"
export TERM="${TERM:-xterm-256color}"

# ── CPU ────────────────────────────────────────────────────────────────────

get_cpu_usage() {
    if command -v ps &>/dev/null; then
        local total cpu_count
        total=$(ps -A -o %cpu= 2>/dev/null | awk '{s+=$1} END {printf "%.0f", s}')
        cpu_count=$(sysctl -n hw.ncpu 2>/dev/null || echo 4)
        echo $((total / cpu_count))
    else echo "0"; fi
}

# ── MEM ────────────────────────────────────────────────────────────────────

get_mem_usage() {
    if command -v vm_stat &>/dev/null; then
        local page_size mem_total pages_used mem_used
        page_size=$(sysctl -n hw.pagesize 2>/dev/null || echo 16384)
        mem_total=$(sysctl -n hw.memsize 2>/dev/null || echo 8589934592)
        pages_used=$(vm_stat | awk '/Pages active/ {print $3}' | tr -d '.')
        mem_used=$((pages_used * page_size))
        echo $((mem_used * 100 / mem_total))
    else echo "0"; fi
}

# ── 活跃网口自动检测 ───────────────────────────────────────────────────────

get_active_interface() {
    route get default 2>/dev/null | awk '/interface:/ {print $2}'
}

# ── 网速（全局变量存上一轮采样） ──────────────────────────────────────────

PREV_NET_IN=0; PREV_NET_OUT=0; PREV_NET_TIME=0
NET_SPEED_RESULT="0 0"

get_net_speed() {
    local iface
    iface=$(get_active_interface)
    [ -z "$iface" ] && { NET_SPEED_RESULT="0 0"; return; }

    local now in_bytes out_bytes
    now=$(date +%s)
    # macOS netstat: Ibytes=第7列, Obytes=第10列；取 Link 行避免地址行的 "-" 列
    read -r in_bytes out_bytes <<< "$(netstat -ib -I "$iface" 2>/dev/null | awk '/<Link/ {print $7, $10}')"

    if [ "$PREV_NET_TIME" -eq 0 ] || [ "$PREV_NET_IN" -eq 0 ]; then
        PREV_NET_IN=$in_bytes; PREV_NET_OUT=$out_bytes; PREV_NET_TIME=$now
        NET_SPEED_RESULT="0 0"; return
    fi

    local elapsed=$((now - PREV_NET_TIME)); [ "$elapsed" -lt 1 ] && elapsed=1
    local in_speed=$(( (in_bytes - PREV_NET_IN) / elapsed ))
    local out_speed=$(( (out_bytes - PREV_NET_OUT) / elapsed ))

    PREV_NET_IN=$in_bytes; PREV_NET_OUT=$out_bytes; PREV_NET_TIME=$now
    NET_SPEED_RESULT="$in_speed $out_speed"
}

# ── 会话计时 ───────────────────────────────────────────────────────────────

SESSION_START_FILE="/tmp/claude-catgirl-session-start"

get_elapsed_time() {
    # 优先从临时文件读（由监控脚本自己创建）
    if [ -f "$SESSION_START_FILE" ]; then
        local start now diff
        start=$(cat "$SESSION_START_FILE")
        now=$(date +%s)
        diff=$((now - start))
        printf '%dm' $((diff / 60))
        return
    fi
    # 回退：从 session JSON 的 startedAt 计算
    local session_file started_ms started_s now elapsed_s
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    if [ -n "$session_file" ] && [ -f "$session_file" ] && command -v jq &>/dev/null; then
        started_ms=$(jq -r '.startedAt // 0' "$session_file" 2>/dev/null)
        if [ "$started_ms" -gt 0 ] 2>/dev/null; then
            started_s=$((started_ms / 1000))
            now=$(date +%s)
            elapsed_s=$((now - started_s))
            [ "$elapsed_s" -lt 0 ] && elapsed_s=0
            printf '%dm' $((elapsed_s / 60))
            return
        fi
    fi
    echo "0m"
}

# ── Token 统计 ─────────────────────────────────────────────────────────────

CLAUDE_SESSION_DIR="$HOME/.claude/sessions"

get_session_jsonl() {
    local session_file sid cwd
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    [ -z "$session_file" ] && return 1
    sid=$(jq -r '.sessionId // empty' "$session_file" 2>/dev/null)
    cwd=$(jq -r '.cwd // empty' "$session_file" 2>/dev/null)
    [ -z "$sid" ] && return 1
    if [ -n "$cwd" ]; then
        local dir_name
        dir_name=$(echo "$cwd" | sed 's|^/||; s|/|-|g')
        local jsonl="$HOME/.claude/projects/${dir_name}/${sid}.jsonl"
        [ -f "$jsonl" ] && { echo "$jsonl"; return; }
    fi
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

# ── 读取模型信息（session JSON） ──────────────────────────────────────────

get_model_info() {
    # 1. 优先从 session JSON 读模型名
    local session_file model
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    if [ -n "$session_file" ] && [ -f "$session_file" ] && command -v jq &>/dev/null; then
        model=$(jq -r '.model // ""' "$session_file" 2>/dev/null)
        [ -n "$model" ] && [ "$model" != "null" ] && { echo "$model"; return; }
    fi
    # 2. 从 claude settings.json 读 ANTHROPIC_MODEL（DeepSeek 等代理场景）
    local settings_json="$HOME/.claude/settings.json"
    if [ -f "$settings_json" ] && command -v jq &>/dev/null; then
        model=$(jq -r '.env.ANTHROPIC_MODEL // ""' "$settings_json" 2>/dev/null)
        [ -n "$model" ] && [ "$model" != "null" ] && { echo "$model"; return; }
    fi
    # 3. 未知模型
    echo "—"
}

# ── Claude CLI 版本 ────────────────────────────────────────────────────────

get_claude_version() {
    claude --version 2>/dev/null || echo "—"
}

# ── Solavie 版本（从 git 提交次数自动计算） ────────────────────────────────

get_solavie_version() {
    echo "V1.$(cd "$SCRIPT_DIR/.." && git rev-list --count HEAD 2>/dev/null || echo "0")"
}

# ── UI 辅助 ────────────────────────────────────────────────────────────────

make_bar() {
    local val=$1 total=10
    [ "$val" -lt 0 ] && val=0; [ "$val" -gt 100 ] && val=100
    local filled=$((val * total / 100)) empty=$((total - filled))
    local bar=""
    for ((i=0; i<filled; i++)); do bar+="█"; done
    for ((i=0; i<empty; i++)); do bar+="░"; done
    echo "$bar"
}

format_number() {
    local n=$1
    python3 -c "print(f'{int($n):,}')" 2>/dev/null || echo "$n"
}

format_speed() {
    local bytes=$1
    [ "$bytes" -lt 0 ] && bytes=0
    if [ "$bytes" -ge 1048576 ]; then
        python3 -c "print(f'{int($bytes/1048576*10)/10:.1f}MB')" 2>/dev/null || echo "${bytes}B"
    elif [ "$bytes" -ge 1024 ]; then
        echo "$((bytes / 1024))KB"
    else
        echo "${bytes}B"
    fi
}

# ── 视觉宽度填充（按 emoji 实际占宽对齐） ──────────────────────────────────

pad_visual() {
    local str="$1" target=$2
    local w
    w=$(python3 -c "
s = '''$str'''
w = 0
for ch in s:
    cp = ord(ch)
    if 0xfe00 <= cp <= 0xfe0f:
        w += 0          # 变体选择符（如 🏷 后的 ️）零宽度
    elif (0x2e80 <= cp <= 0x9fff        # CJK 统一表意 / 部首
       or 0xac00 <= cp <= 0xd7af        # 韩文音节
       or 0xf900 <= cp <= 0xfaff        # CJK 兼容
       or 0xff01 <= cp <= 0xff60        # 全角形式
       or 0x1f000 <= cp <= 0x1ffff      # 表情 / 麻将 / 扑克
       or 0x20000 <= cp <= 0x2ffff):    # CJK 扩展 B
        w += 2
    else:
        w += 1
print(w)
" 2>/dev/null || echo "${#str}")
    if [ "$w" -lt "$target" ]; then
        local pad=$((target - w))
        printf '%s%*s' "$str" "$pad" ""
    else
        printf '%s' "$str"
    fi
}

# ── 两端对齐填充（emoji 靠左，数值靠右） ─────────────────────────────────

justify() {
    local left="$1" right="$2" target=$3
    local lw rw pad
    read -r lw rw <<< "$(python3 -c "
import sys
def vw(s):
    w=0
    for ch in s:
        cp=ord(ch)
        if 0xfe00<=cp<=0xfe0f: w+=0
        elif (0x2e80<=cp<=0x9fff or 0xac00<=cp<=0xd7af or 0xf900<=cp<=0xfaff
           or 0xff01<=cp<=0xff60 or 0x1f000<=cp<=0x1ffff or 0x20000<=cp<=0x2ffff): w+=2
        else: w+=1
    return w
l = '''$left'''
r = '''$right'''
print(vw(l), vw(r))
" 2>/dev/null || echo "0 0")"
    pad=$((target - lw - rw))
    [ "$pad" -lt 0 ] && pad=0
    printf '%s%*s%s' "$left" "$pad" "" "$right"
}

# ── 渲染 3 行 Mac 状态 ─────────────────────────────────────────────────────

render_mac_status() {
    local cpu mem total_output
    cpu=$(get_cpu_usage)
    mem=$(get_mem_usage)
    total_output=$(get_total_output_tokens)

    local pane_w pane_h
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_w" ] || [ "$pane_w" -lt 20 ] && pane_w=50

    # 数据采集
    local cpu_bar mem_bar
    cpu_bar=$(make_bar "$cpu")
    mem_bar=$(make_bar "$mem")

    # 网速
    local net_speed in_speed out_speed in_fmt out_fmt
    get_net_speed          # 用全局变量传结果，避免 $() 子 shell 丢失 PREV_NET_*
    net_speed="$NET_SPEED_RESULT"
    in_speed=$(echo "$net_speed" | awk '{print $1}')
    out_speed=$(echo "$net_speed" | awk '{print $2}')
    in_fmt=$(format_speed "$in_speed")
    out_fmt=$(format_speed "$out_speed")

    # 其他数据
    local elapsed model_info claude_ver solavie_ver
    elapsed=$(get_elapsed_time)
    model_info=$(get_model_info)
    claude_ver=$(get_claude_version)
    solavie_ver=$(get_solavie_version)

    # 颜色
    local RST='\033[0m' CYAN='\033[36m' PURPLE='\033[35m'
    local YELLOW='\033[33m' BLUE='\033[34m' GRAY='\033[90m' GREEN='\033[32m'

    # 行1: CPU + MEM + 网速
    # 行2: 模型 + Token + 会话时间
    # 行3: Solavie版本 + Claude版本
    # 两端对齐：emoji 靠左，数值/单位靠右，中间留白撑满 SLOT
    local SLOT=25
    local cpu_cell mem_cell net_cell
    local model_cell token_cell time_cell
    local solavie_cell ver_cell

    cpu_cell=$(justify "💻 CPU $cpu_bar" "$cpu%" $SLOT)
    mem_cell=$(justify "💾 MEM $mem_bar" "$mem%" $SLOT)
    net_cell=$(justify "📡 ↓$in_fmt" "↑$out_fmt" $SLOT)

    model_cell=$(justify "🤖" "$model_info" $SLOT)
    token_cell=$(justify "📊" "$(format_number "$total_output") tok" $SLOT)
    time_cell=$(justify "⏱" "$elapsed" $SLOT)

    solavie_cell=$(justify "🎀" "Solavie $solavie_ver" $SLOT)
    ver_cell=$(justify "🏷️" "$claude_ver" $SLOT)

    printf '\033[2J\033[H  %b%s%b %b%s%b %b%s\n  %b%s%b %b%s%b %s\n  %b%s %b%s' \
        "$CYAN" "$cpu_cell" "$RST" \
        "$PURPLE" "$mem_cell" "$RST" \
        "$GREEN" "$net_cell" \
        "$YELLOW" "$model_cell" "$RST" \
        "$BLUE" "$token_cell" "$RST" \
        "$time_cell" \
        "$CYAN" "$solavie_cell" \
        "$GRAY" "$ver_cell"
}

# ── 主循环 ─────────────────────────────────────────────────────────────────

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM
tput civis 2>/dev/null || true

while true; do
    render_mac_status
    sleep 1
done
