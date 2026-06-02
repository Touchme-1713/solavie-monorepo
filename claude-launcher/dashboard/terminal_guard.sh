#!/opt/homebrew/bin/bash
# ============================================================================
# 💬 终端守护 — pane 2 自动复活脚本
# SSH logout / exit 后自动重启 shell，防止窗格意外关闭喵~
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# 温柔的提示语
echo -e "\033[36m💬 第二部分 — 小索会一直守护这个终端喵~\033[0m"
echo -e "\033[90m   直接 ssh 连远程、exit 退出后自动复活\033[0m"
echo -e "\033[90m   实在想关窗格的话：tmux kill-pane 或两下 Ctrl+D 就行\033[0m"
echo

while true; do
    # 启动默认 shell，退出后自动复活
    if command -v zsh &>/dev/null; then
        zsh 2>/dev/null
    elif command -v bash &>/dev/null; then
        bash 2>/dev/null
    else
        sh 2>/dev/null
    fi

    # shell 退出后给个提示再重启
    echo -e "\n\033[90m🔁 shell 已退出，小索帮你重启终端...\033[0m"
    sleep 1
done
