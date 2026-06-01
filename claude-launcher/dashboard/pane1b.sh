#!/opt/homebrew/bin/bash
# 📋 pane2 — 小索调试中心喵～
# 上区: 代码改动卡片（/tmp/catgirl-change.txt）
# 下区: 调试日志（/tmp/catgirl-debug.log）

LOG_FILE="/tmp/catgirl-debug.log"
CHANGE_FILE="/tmp/catgirl-change.txt"

touch "$LOG_FILE" "$CHANGE_FILE"
tput civis 2>/dev/null || true

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

while true; do
    # 获取 pane 行数
    rows=$(stty size 2>/dev/null | awk '{print $1}')
    [ -z "$rows" ] || [ "$rows" -lt 5 ] && rows=15

    printf '\033[2J\033[H'
    printf '  \033[36m📋 小索调试中心\033[0m\n'
    printf '  %s\n' "$(printf '%.0s─' {1..55})"

    used=3  # 标题 + 分隔线

    # ── 代码改动卡片 ──────────────────────────
    if [ -s "$CHANGE_FILE" ]; then
        card_lines=0
        while IFS= read -r line; do
            card_lines=$((card_lines + 1))
        done < "$CHANGE_FILE"
        card_height=$((card_lines + 3))  # 内容 + 上下边框 + 间距

        if [ $((used + card_height + 3)) -lt "$rows" ]; then
            printf '  \033[33m┌─ [代码改动] ──────────────────────────────┐\033[0m\n'
            used=$((used + 1))
            while IFS= read -r line; do
                case "$line" in
                    "📝"*) printf '  \033[33m│\033[0m \033[36m%s\033[0m\n' "$line" ;;
                    "-"*)  printf '  \033[33m│\033[0m \033[31m%s\033[0m\n' "$line" ;;
                    "+"*)  printf '  \033[33m│\033[0m \033[32m%s\033[0m\n' "$line" ;;
                    *)     printf '  \033[33m│\033[0m %s\n' "$line" ;;
                esac
                used=$((used + 1))
            done < "$CHANGE_FILE"
            printf '  \033[33m└────────────────────────────────────────────┘\033[0m\n'
            used=$((used + 1))
            printf '  %s\n' "$(printf '%.0s─' {1..55})"
            used=$((used + 1))
        fi
    fi

    # ── 调试日志 ──────────────────────────────
    log_rows=$((rows - used - 2))
    [ "$log_rows" -lt 1 ] && log_rows=1

    printf '  \033[90m[调试日志]\033[0m\n'
    tail -"$log_rows" "$LOG_FILE" 2>/dev/null | while IFS= read -r line; do
        printf '  %s\n' "$line"
    done

    sleep 1
done
