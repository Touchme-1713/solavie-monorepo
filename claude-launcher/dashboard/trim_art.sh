#!/usr/bin/env bash
# ============================================================================
# ✂️ 整理像素图工具 — 裁剪左右全空白列 + 渲染为 ANSI 真彩色
#
# 用法: ./trim_art.sh <输入文件> [输出文件]
#   - 输入文件: 带 BBCode 颜色标签的像素画 .txt
#   - 输出文件: 裁剪+渲染后的 ANSI 文件（默认覆盖输入文件）
#
# 原理：解析所有颜色标签成网格，找到全空白的列并裁剪掉喵～
# ============================================================================

set -euo pipefail

INPUT="${1:-}"
OUTPUT="${2:-}"
[ -z "$INPUT" ] && {
    echo "❌ 用法: $0 <输入文件> [输出文件]"
    exit 1
}
[ -f "$INPUT" ] || { echo "❌ 文件不存在: $INPUT"; exit 1; }
[ -z "$OUTPUT" ] && OUTPUT="$INPUT"

TMP=$(mktemp /tmp/trim_art_XXXXXX.py)
trap 'rm -f "$TMP"' EXIT

cat > "$TMP" << 'PYEOF'
import re, sys

with open(sys.argv[1], 'r', encoding='utf-8') as f:
    content = f.read()

# 剥离格式标记
content = re.sub(r'\[/?size[^\]]*\]', '', content)
content = re.sub(r'\[/?font[^\]]*\]', '', content)
content = content.replace('&amp;', '&')
content = content.replace('&lt;', '<')
content = content.replace('&gt;', '>')
content = content.replace('&nbsp;', ' ')
content = re.sub(r'<span[^>]*>', '', content)
content = content.replace('</span>', '')

BLANK = '⠀'  # Braille blank

# 解析为带颜色信息的网格
lines_data = []
for raw_line in content.strip('\n').split('\n'):
    raw_line = raw_line.rstrip('\r')
    if not raw_line.strip():
        continue
    line = []
    pos = 0
    while pos < len(raw_line):
        m = re.match(r'\[color=#([0-9a-fA-F]{6})\](.*?)(?:\[/color\]|\Z)', raw_line[pos:], re.DOTALL)
        if m:
            hex_c = m.group(1)
            inner = m.group(2)
            r, g, b = int(hex_c[0:2], 16), int(hex_c[2:4], 16), int(hex_c[4:6], 16)
            for c in inner:
                line.append(((r,g,b), c))
            pos += m.end()
            continue
        m = re.match(r'\[/color\]', raw_line[pos:])
        if m:
            pos += m.end()
            continue
        line.append(((128,128,128), raw_line[pos]))
        pos += 1
    if line:
        lines_data.append(line)

if not lines_data:
    print("⚠️  没有内容", file=sys.stderr)
    sys.exit(0)

width = len(lines_data[0])
height = len(lines_data)

# 找到全空白的列
keep_col = []
for col in range(width):
    all_blank = True
    for row in range(height):
        if col < len(lines_data[row]) and lines_data[row][col][1] != BLANK and lines_data[row][col][1] != ' ':
            all_blank = False
            break
    if not all_blank:
        keep_col.append(col)

if not keep_col:
    print("⚠️  所有列都是空白", file=sys.stderr)
    sys.exit(0)

cropped_w = len(keep_col)
orig_w = width
print(f"✂️  裁剪: {orig_w}列 → {cropped_w}列 (左-{keep_col[0]}, 右-{orig_w - keep_col[-1] - 1})", file=sys.stderr)

# 渲染为 ANSI 真彩色
output_lines = []
for row in range(height):
    rendered = ''
    for col in keep_col:
        (r,g,b), c = lines_data[row][col]
        rendered += f'\033[38;2;{r};{g};{b}m{c}\033[0m'
    output_lines.append(rendered)

output = '\n'.join(output_lines) + '\033[0m\n'

with open(sys.argv[2], 'w', encoding='utf-8') as f:
    f.write(output)

print(f"✅ 已保存: {sys.argv[2]}  ({height}行, {cropped_w}列)", file=sys.stderr)
PYEOF

python3 "$TMP" "$INPUT" "$OUTPUT"
