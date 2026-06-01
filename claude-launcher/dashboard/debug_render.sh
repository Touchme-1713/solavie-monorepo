#!/opt/homebrew/bin/bash
# 诊断脚本：模拟 render_minimal 的 printf 输出
source "$(cd "$(dirname "$0")" && pwd)/config.sh" 2>/dev/null

CYAN='\033[36m'; PURPLE='\033[35m'; RST='\033[0m'
YELLOW='\033[33m'; BLUE='\033[34m'; GRAY='\033[90m'

cpu_bar="██████░░░░"; cpu="60"
mem_bar="████░░░░░░"; mem="41"
state_ico="💤"; state_txt="待机中..."
token_str="10,000 tok  ← +500"
pane_w=$(stty size 2>/dev/null | awk '{print $2}')
pane_w=${pane_w:-80}
printf -v sep_line '%*s' "$pane_w" ''; sep_line=${sep_line// /-}
info_line="🌱 main"
elapsed="5m"
device_lines="📋 远程设备 (1/1)\n  MyPC (1.2.3.4) ✅"

printf -v out \
    '\033[H\033[J%b💻 CPU %s %s%%   %b💾 MEM %s %s%%%b\n'\
'%b%s %s   %b📊 %s%b\n'\
'%b%s%b\n'\
'%b%s%b\n'\
'%b⏱ %s%b\n'\
'%b' \
    "$CYAN" "$cpu_bar" "$cpu" \
    "$PURPLE" "$mem_bar" "$mem" "$RST" \
    "$YELLOW" "$state_ico" "$state_txt" \
    "$BLUE" "$token_str" "$RST" \
    "$GRAY" "$sep_line" "$RST" \
    "$GRAY" "$info_line" "$RST" \
    "$GRAY" "$elapsed" "$RST" \
    "$device_lines"

# 输出1：转义序列原样输出（hexdump确认）
printf '%b' "$out" > /tmp/debug_render_raw.txt
xxd /tmp/debug_render_raw.txt | head -10

echo "---WC---"
printf '%b' "$out" | wc -l

echo "---OUTPUT---"
printf '%b' "$out"
