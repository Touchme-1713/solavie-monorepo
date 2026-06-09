#!/bin/bash
# ┌─────────────────────────────────────────────────────┐
# │  🎀 Solavie 数学小黑板 · blackboard.sh               │
# │  Master 的 pane 2 = 随时可擦的数学黑板               │
# └─────────────────────────────────────────────────────┘
#
# 使用方式：
#   薇儿把公式写入 /tmp/vier-blackboard.txt
#   然后 tmux send-keys 到 pane 2 清屏 + 显示
#
#   公式用 Unicode 字符排版，终端里直接能看：
#     → ← ↑ ↓  ≈ ≠ ≤ ≥  ±  ∞  ∫  √  ∂  α β γ δ ε θ
#     λ μ π σ τ φ ω  ² ³ ⁿ  × ÷  ─ │ ┌┐ └┘ ├┤ ┬┴ ┼
#
# 命令：
#   echo "公式内容" | blackboard.sh write    写入黑板文件
#   blackboard.sh show                       推到 pane 2 显示
#   blackboard.sh clear                      清空黑板
#   blackboard.sh push "内容"                一步到位：写入+显示

BLACKBOARD_FILE="/tmp/vier-blackboard.txt"
TARGET_PANE="${BLACKBOARD_PANE:-claude-catgirl:0.2}"

push_to_pane() {
    # 清除 pane 2 当前输入 → 清屏 → 显示黑板内容
    tmux send-keys -t "$TARGET_PANE" C-c
    tmux send-keys -t "$TARGET_PANE" "clear && cat $BLACKBOARD_FILE" Enter
}

case "${1:-show}" in
    write)
        # 从 stdin 读取，写入黑板文件
        cat > "$BLACKBOARD_FILE"
        echo "✓ 黑板内容已写入 $BLACKBOARD_FILE"
        echo "  共 $(wc -l < "$BLACKBOARD_FILE" | tr -d ' ') 行"
        ;;

    show)
        # 显示当前黑板内容
        if [ -f "$BLACKBOARD_FILE" ] && [ -s "$BLACKBOARD_FILE" ]; then
            push_to_pane
        else
            echo "📭 黑板上还没有内容喵~"
        fi
        ;;

    push)
        # 一步到位：写入 + 显示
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
        echo "  blackboard.sh write    从 stdin 写入黑板文件"
        echo "  blackboard.sh show     推到 pane 2 显示"
        echo "  blackboard.sh clear    清空黑板"
        echo "  blackboard.sh push ... 一步写入+显示"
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
