#!/opt/homebrew/bin/bash
# ============================================================================
# 🐱 左窗格：猫娘像素动画（文本帧版）
# 读取 Master 手绘的 .txt 像素帧，居中展示在 tmux 左窗格喵～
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

# ── 状态说明（fallback 用） ──────────────────────────────────────────

state_emoji() {
    case "$1" in thinking) echo "🤔" ;; working)  echo "🔧" ;; waiting)  echo "⏳" ;; idle)     echo "💤" ;; *) echo "❓" ;; esac
}

state_text() {
    case "$1" in thinking) echo "🧠 小索思考中..." ;; working)  echo "🔧 小索工作中..." ;; waiting)  echo "⏳ 等待确认..." ;; idle)     echo "💤 待机中..." ;; *) echo "❓ 未知状态" ;; esac
}

# ── 帧渲染 ──────────────────────────────────────────────────────────

render_frame() {
    local state="$1"
    local txt; txt="$FRAME_DIR/$state/frame.txt"

    # ── 底部页脚信息 ──
    local footer="🎀 Solavie ${SOLAVIE_DISPLAY_VERSION}  🤖 ${LLM_SERVER_LABEL}"

    # ── 有文本帧 → 在窗格中适配显示 Master 手绘像素画 ──
    if [ -f "$txt" ]; then
        clear
        local pane_h pane_w
        read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
        [ -z "$pane_h" ] || [ "$pane_h" -lt 6 ] && pane_h=25  # 留 1 行给页脚
        [ -z "$pane_w" ] || [ "$pane_w" -lt 10 ] && pane_w=80

        local avail_h=$((pane_h - 1))  # 底部一行给页脚
        local total_lines
        total_lines=$(wc -l < "$txt" 2>/dev/null | tr -d ' ')
        [ -z "$total_lines" ] || [ "$total_lines" -eq 0 ] && total_lines=40

        # ── 水平居中裁剪：防换行 ──
        crop_horiz() {
            python3 -c "
                import sys, re
                ESC = chr(27)
                pane_w = int(sys.argv[1])
                # 匹配 ANSI 前缀+字符+复位码为一个完整像素
                pat = fr'({ESC}\[[0-9;]*m.{ESC}\[0m)'
                for line in sys.stdin:
                    line = line.rstrip(chr(10))
                    parts = re.findall(pat, line)
                    vis_len = len(parts) if parts else len(line)
                    if vis_len <= pane_w:
                        print(line)
                    else:
                        off = (vis_len - pane_w) // 2
                        if parts:
                            print(''.join(parts[off:off+pane_w]))
                        else:
                            print(line[off:off+pane_w])
            " "$pane_w"
        }

        local printed=0
        if [ "$total_lines" -le "$avail_h" ]; then
            # 帧完全放得下 → 垂直居中 + 水平居中裁剪
            local pad_top=$(((avail_h - total_lines) / 2))
            [ "$pad_top" -lt 0 ] && pad_top=0
            for ((i=0; i<pad_top; i++)); do echo; done
            cat "$txt" | crop_horiz
            printed=$((pad_top + total_lines))
        else
            # 帧比窗格高 → 垂直居中裁剪 + 水平居中裁剪
            local offset=$(((total_lines - avail_h) / 2))
            tail -n "+$((offset + 1))" "$txt" | head -n "$avail_h" | crop_horiz
            printed=$avail_h
        fi

        # 填充到页脚前一行
        for ((i=printed; i<avail_h; i++)); do echo; done
        # ── 底部页脚 ──
        echo -e "${footer}"

        return
    fi

    # ── 无文本帧 → 文字 fallback ──
    local emoji; emoji=$(state_emoji "$state")
    local text; text=$(state_text "$state")
    clear
    local pane_h pane_w
    read -r pane_h pane_w <<< "$(stty size 2>/dev/null)"
    [ -z "$pane_h" ] || [ "$pane_h" -lt 6 ] && pane_h=25
    [ -z "$pane_w" ] || [ "$pane_w" -lt 10 ] && pane_w=80
    local avail_h=$((pane_h - 1))
    echo ""
    echo ""
    echo "     🐱 小索仪表盘"
    echo "     ─────────────"
    echo ""
    echo "     ${emoji} ${text}"
    echo ""
    echo "     将 frame.txt"
    echo "     放入 frames/${state}/"
    echo "     即可显示像素画"
    for ((i=10; i<avail_h; i++)); do echo; done
    # ── 底部页脚 ──
    echo -e "${footer}"
}

# ── 主循环 ──────────────────────────────────────────────────────────

cleanup() { tput cnorm 2>/dev/null || true; clear; exit 0; }
trap cleanup EXIT INT TERM

tput civis 2>/dev/null || true

main_loop() {
    local state="$DEFAULT_STATE"
    local prev_state=""

    sleep 0.3

    while true; do
        local new_state; new_state=$(detect_state)
        if [ "$new_state" != "$state" ]; then
            state="$new_state"
            render_frame "$state"
        fi
        sleep "${POLL_INTERVAL:-0.3}"
    done
}

main_loop
