#!/opt/homebrew/bin/bash
# pane2 — 薇儿调试终端
# CHANGE: /tmp/catgirl-change.txt
# LOG:    /tmp/catgirl-debug.log

LOG_FILE="/tmp/catgirl-debug.log"
CHANGE_FILE="/tmp/catgirl-change.txt"

touch "$LOG_FILE" "$CHANGE_FILE"
tput civis 2>/dev/null || true

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

# 深浅配色
RST='\033[0m'
C_TITLE='\033[38;5;81m'     # 亮青
C_BORDER='\033[38;5;236m'   # 深灰边框
C_BORDER2='\033[38;5;240m'  # 稍亮灰
C_LABEL='\033[38;5;117m'    # 淡蓝
C_FILE='\033[38;5;103m'     # 靛灰
C_REM='\033[38;5;210m'      # 淡红
C_ADD='\033[38;5;150m'      # 淡绿
C_EFFECT='\033[38;5;222m'   # 淡黄
C_INFO='\033[38;5;245m'     # 中灰
C_EXEC='\033[38;5;139m'     # 紫灰
C_DONE='\033[38;5;114m'     # 青绿
C_STAT='\033[38;5;242m'     # 暗灰 — 状态栏
C_RECV='\033[38;5;61m'      # 暗紫 — 等待中

W=56

CLOCK_SPIN=0
while true; do
    rows=$(stty size 2>/dev/null | awk '{print $1}')
    [ -z "$rows" ] || [ "$rows" -lt 5 ] && rows=15

    now=$(date '+%H:%M:%S')
    log_count=$(wc -l < "$LOG_FILE" 2>/dev/null || echo 0)
    CLOCK_SPIN=$(( (CLOCK_SPIN + 1) % 4 ))
    spin_ch='─'
    [ "$CLOCK_SPIN" -eq 0 ] && spin_ch='═'  # 底部横线动画

    printf '\033[2J\033[H'

    # ── 标题 ────────────────────────────────
    printf '%b  ┌─── catgirl-debug v1.0 ' "$C_TITLE"
    printf '%*s┐%b\n' $((W - 24)) "" "$RST"
    used=2

    # ── 改动卡片 ────────────────────────────
    if [ -s "$CHANGE_FILE" ]; then
        mapfile -t card < "$CHANGE_FILE"
        printf '%b  │%b\n' "$C_BORDER" "$RST"
        used=$((used + 1))

        for line in "${card[@]}"; do
            case "$line" in
                "📝"*) txt="${line#📝 }"; printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_LABEL" "$txt" "$RST" ;;
                "📂"*) txt="${line#📂 }"; printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_FILE" "$txt" "$RST" ;;
                "-"*)  printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_REM" "$line" "$RST" ;;
                "+"*)  printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_ADD" "$line" "$RST" ;;
                "🎯"*) txt="${line#🎯 }"; printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_EFFECT" "$txt" "$RST" ;;
                *)     printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_INFO" "$line" "$RST" ;;
            esac
            used=$((used + 1))
        done
        printf '%b  │%b\n' "$C_BORDER" "$RST"
        used=$((used + 1))
    fi

    # ── 日志 ────────────────────────────────
    # 留底部 4 行给状态栏
    # 自下而上排版：先预读日志确定行数，空白填充放在上面
    local max_log_rows=$((rows - used - 4))
    [ "$max_log_rows" -lt 0 ] && max_log_rows=0
    mapfile -t logs < <(tail -"$max_log_rows" "$LOG_FILE" 2>/dev/null)
    local actual_log_lines=${#logs[@]}

    sep_len=$((W - 13))
    sep=$(printf '%*s' "$sep_len" '' | tr ' ' '─')
    printf '%b  ├─── log ──── %s┤%b\n' "$C_BORDER" "$sep" "$RST"
    used=$((used + 1))

    # ── 空白填充（上面留空，日志贴底） ──
    local filler_count=$((rows - 4 - used - actual_log_lines))
    [ "$filler_count" -lt 0 ] && filler_count=0
    for ((i = 0; i < filler_count; i++)); do
        printf '%b  │%b\n' "$C_BORDER" "$RST"
        used=$((used + 1))
    done

    # ── 日志内容 ──
    for line in "${logs[@]}"; do
        clean=$(echo "$line" | sed 's/[✅✏️🔍📂🔄🎀💻🐱]//g')
        if [[ "$line" == *"[DONE]"* ]]; then
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_DONE" "$clean" "$RST"
        elif [[ "$line" == *"[EXEC]"* ]]; then
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_EXEC" "$clean" "$RST"
        else
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_INFO" "$clean" "$RST"
        fi
        used=$((used + 1))
    done

    # ── 系统状态栏 ───────────────────────────
    printf '%b  ├─── status ────────────────────────────────────────┤%b\n' "$C_BORDER2" "$RST"
    printf '%b  │  time  %s  │  lines  %-5d  │  rows  %-3d%b\n' "$C_STAT" "$now" "$log_count" "$rows" "$RST"
    printf '%b  │  %s  listening  %s%b\n' "$C_STAT" "$(printf ' %.0s' {1..20})" "$spin_ch" "$RST"
    printf '%b  └──────────────────────────────────────────────────────┘%b' "$C_BORDER" "$RST"

    sleep 1
done
