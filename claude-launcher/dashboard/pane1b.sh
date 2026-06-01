#!/opt/homebrew/bin/bash
# 📋 pane2 — 小索调试日志实时查看器喵～
LOG_FILE="/tmp/catgirl-debug.log"

# 确保日志文件存在
touch "$LOG_FILE"

# 清屏
clear
echo "  📋 小索调试日志"
echo "  $(printf '%.0s─' {1..50})"

# tail -f 实时跟踪日志
tail -f "$LOG_FILE"
