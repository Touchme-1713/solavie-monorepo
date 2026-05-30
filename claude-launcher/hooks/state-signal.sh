#!/bin/bash
# ============================================================================
# 📡 状态信号脚本
# 由 Claude Code 钩子调用，向仪表盘报告运行状态
# 仪表盘的 catgirl_pane.sh 会读取这个信号来自动切换猫娘动画
# ============================================================================
# 用法: ./state-signal.sh <thinking|working|waiting|idle>
# ============================================================================

STATE_SIGNAL_FILE="${STATE_SIGNAL_FILE:-/tmp/claude-catgirl-state}"
SIGNAL="${1:-idle}"

# 验证信号值
case "$SIGNAL" in
    thinking|working|waiting|idle) ;;
    *)
        echo "⚠ 未知状态: $SIGNAL (允许: thinking / working / waiting / idle)"
        exit 1
        ;;
esac

# 写入信号文件
echo "$SIGNAL" > "$STATE_SIGNAL_FILE"

# 也尝试写入项目目录（供多会话场景）
PROJECT_SIGNAL_DIR="${CLAUDE_PROJECT_DIR:-$HOME/.claude/projects}"
mkdir -p "$PROJECT_SIGNAL_DIR"
echo "$SIGNAL" > "$PROJECT_SIGNAL_DIR/state-signal" 2>/dev/null || true

exit 0
