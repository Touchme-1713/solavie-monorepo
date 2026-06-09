#!/bin/bash
# ┌─────────────────────────────────────────────────────┐
# │  🎀 Solavie 数学小黑板 · blackboard.sh               │
# │  Master 的 pane 2 = 随时可擦的数学黑板               │
# └─────────────────────────────────────────────────────┘
# 使用方式：
#   blackboard.sh box          从 stdin 读内容 → 自动画框 → 显示
#   blackboard.sh pad <N>      从 stdin 读 → 每行补到视觉宽度 N
#   blackboard.sh show         推到 pane 2 显示
#   blackboard.sh clear        擦黑板
#   blackboard.sh push "..."   一步写入+显示（纯文本不画框）

BLACKBOARD_FILE="/tmp/vier-blackboard.txt"
TARGET_PANE="${BLACKBOARD_PANE:-claude-catgirl:0.2}"

# ── 视觉宽度计算 ─────────────────────────────
# 汉字/emoji = 2列, 框线符号/ASCII = 1列
visual_width() {
    python3 -c "
import unicodedata, sys
s = sys.stdin.read().rstrip('\n')
w = sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in s)
sys.stdout.write(str(w))
"
}

# 补到目标视觉宽度
pad_visual() {
    local target="$1"
    python3 -c "
import unicodedata, sys
target = int(sys.argv[1])
for line in sys.stdin:
    line = line.rstrip('\n')
    w = sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in line)
    pad = target - w
    if pad > 0:
        print(line + ' ' * pad)
    else:
        print(line)
" "$target"
}

# 推到 pane 2
push_to_pane() {
    tmux send-keys -t "$TARGET_PANE" C-c
    tmux send-keys -t "$TARGET_PANE" "clear && cat $BLACKBOARD_FILE" Enter
}

# ── 命令路由 ─────────────────────────────────

case "${1:-show}" in
    box)
        # 从 stdin 读 → 自动画圆角框 → 写入 → 显示
        python3 -c '
import unicodedata, sys

def vwidth(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)

lines = sys.stdin.read().split("\n")
if lines and lines[-1] == "":
    lines.pop()  # 去掉末尾空行

max_w = max((vwidth(l) for l in lines), default=0)
# 左右各留 2 格内边距
inner = max_w + 4

# 顶边框
print("╭" + "─" * inner + "╮")
for l in lines:
    w = vwidth(l)
    pad = max_w - w
    print("│  " + l + " " * pad + "  │")
# 底边框
print("╰" + "─" * inner + "╯")
' > "$BLACKBOARD_FILE"
        echo "✓ 黑板已生成 ($(wc -l < "$BLACKBOARD_FILE" | tr -d ' ') 行 · 最大视觉宽度 $(python3 -c "
import unicodedata
lines = open('$BLACKBOARD_FILE').read().split('\n')
print(max((sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in l) for l in lines), default=0))
"))"
        push_to_pane
        ;;

    pad)
        # 从 stdin 读 → 每行补到目标宽度 → 写入 → 显示
        target="${2:-40}"
        cat > /tmp/vier-blackboard-raw.txt
        pad_visual "$target" < /tmp/vier-blackboard-raw.txt > "$BLACKBOARD_FILE"
        echo "✓ 黑板已补到视觉宽度 $target ($(wc -l < "$BLACKBOARD_FILE" | tr -d ' ') 行)"
        push_to_pane
        ;;

    write)
        cat > "$BLACKBOARD_FILE"
        echo "✓ 黑板内容已写入 ($(wc -l < "$BLACKBOARD_FILE" | tr -d ' ') 行)"
        ;;

    show)
        if [ -f "$BLACKBOARD_FILE" ] && [ -s "$BLACKBOARD_FILE" ]; then
            push_to_pane
        else
            echo "📭 黑板上还没有内容喵~"
        fi
        ;;

    push)
        shift
        echo "$*" > "$BLACKBOARD_FILE"
        push_to_pane
        ;;

    clear)
        rm -f "$BLACKBOARD_FILE"
        tmux send-keys -t "$TARGET_PANE" C-c
        tmux send-keys -t "$TARGET_PANE" "clear" Enter
        echo "🧹 黑板已擦干净喵~"
        ;;

    *)
        echo "🎀 Solavie 小黑板 · 用法"
        echo ""
        echo "  blackboard.sh box          从 stdin 读 → 自动画圆角框 → 显示"
        echo "  blackboard.sh pad <N>      从 stdin 读 → 每行补到视觉宽度 N → 显示"
        echo "  blackboard.sh write        从 stdin 写入（不显示）"
        echo "  blackboard.sh show         推到 pane 2 显示"
        echo "  blackboard.sh clear        擦黑板"
        echo "  blackboard.sh push '...'   一步写入+显示（单行纯文本）"
        echo ""
        echo "  当前黑板: $BLACKBOARD_FILE"
        echo "  目标窗格: $TARGET_PANE"
        if [ -f "$BLACKBOARD_FILE" ]; then
            echo "  现有内容: $(wc -l < "$BLACKBOARD_FILE" | tr -d ' ') 行"
        else
            echo "  状态: 空白"
        fi
        ;;
esac
