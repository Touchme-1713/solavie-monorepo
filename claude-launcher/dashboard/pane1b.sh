#!/opt/homebrew/bin/bash
# pane2 — 小索调试终端（机械风极简版）
# CHANGE: /tmp/catgirl-change.txt
# LOG:    /tmp/catgirl-debug.log

LOG_FILE="/tmp/catgirl-debug.log"
CHANGE_FILE="/tmp/catgirl-change.txt"

touch "$LOG_FILE" "$CHANGE_FILE"
tput civis 2>/dev/null || true

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

# 配色
RST='\033[0m'
C_TITLE='\033[38;5;81m'     # 亮青 — 标题
C_BORDER='\033[38;5;239m'   # 深灰 — 边框线
C_LABEL='\033[38;5;117m'    # 淡蓝 — 标签
C_FILE='\033[38;5;103m'     # 靛灰 — 文件
C_REM='\033[38;5;210m'      # 淡红 — 删除
C_ADD='\033[38;5;150m'      # 淡绿 — 新增
C_EFFECT='\033[38;5;222m'   # 淡黄 — 效果
C_INFO='\033[38;5;245m'     # 中灰 — info
C_EXEC='\033[38;5;139m'     # 紫灰 — exec
C_DONE='\033[38;5;114m'     # 青绿 — done

W=56  # 内容区宽度（视觉对齐用）

while true; do
    rows=$(stty size 2>/dev/null | awk '{print $1}')
    [ -z "$rows" ] || [ "$rows" -lt 5 ] && rows=15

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
                "📝"*)
                    txt="${line#📝 }"
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_LABEL" "$txt" "$RST" ;;
                "📂"*)
                    txt="${line#📂 }"
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_FILE" "$txt" "$RST" ;;
                "-"*)
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_REM" "$line" "$RST" ;;
                "+"*)
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_ADD" "$line" "$RST" ;;
                "🎯"*)
                    txt="${line#🎯 }"
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_EFFECT" "$txt" "$RST" ;;
                *)
                    printf '%b  │  %b%s%b\n' "$C_BORDER" "$INFO" "$line" "$RST" ;;
            esac
            used=$((used + 1))
        done
        printf '%b  │%b\n' "$C_BORDER" "$RST"
        used=$((used + 1))
    fi

    # ── 日志 ────────────────────────────────
    log_rows=$((rows - used - 1))
    [ "$log_rows" -lt 2 ] && log_rows=2

    # 分隔线
    sep_len=$((W - 13))
    sep=$(printf '%*s' "$sep_len" '' | tr ' ' '─')
    printf '%b  ├─── log ──── %s┤%b\n' "$C_BORDER" "$sep" "$RST"
    used=$((used + 1))

    mapfile -t logs < <(tail -"$log_rows" "$LOG_FILE" 2>/dev/null)
    for line in "${logs[@]}"; do
        if [[ "$line" == *"[DONE]"* ]]; then
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_DONE" "$(echo "$line" | sed 's/[✅✏️🔍📂🔄🎀💻🐱]//g')" "$RST"
        elif [[ "$line" == *"[EXEC]"* ]]; then
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_EXEC" "$(echo "$line" | sed 's/[✅✏️🔍📂🔄🎀💻🐱]//g')" "$RST"
        else
            printf '%b  │  %b%s%b\n' "$C_BORDER" "$C_INFO" "$(echo "$line" | sed 's/[✅✏️🔍📂🔄🎀💻🐱]//g')" "$RST"
        fi
        used=$((used + 1))
    done

    # ── 填充剩余行 ──────────────────────────
    for ((i = used; i < rows - 1; i++)); do
        printf '%b  │%b\n' "$C_BORDER" "$RST"
    done
    printf '%b  └──────────────────────────────────────────────────────┘%b' "$C_BORDER" "$RST"

    sleep 1
done
