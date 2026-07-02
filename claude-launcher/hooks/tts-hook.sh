#!/bin/bash
# ============================================================================
# 🎤 TTS Stop Hook — 从回复中提取 📢 TTS: 文本，通过守护进程朗读
# ============================================================================
# 作用：无论薇儿是否记得调 speak_text，hook 保证一定出声。
# 去重：如果 MCP speak_text 已经播放过相同文本，hook 自动跳过。
# ============================================================================

set -euo pipefail

DAEMON_SOCK="/tmp/claude-tts.sock"
MARKER_FILE="/tmp/claude-tts-last-text"
PYTHON_BIN="/Users/clstmleng/kokoro-venv/bin/python3"

# ── 1. 从 stdin 解析 transcript_path ──
TRANSCRIPT_PATH=$(python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    print(data.get('transcript_path', ''))
except Exception:
    print('')
" 2>/dev/null)

# ── 2. 提取最后一条 assistant 消息中的 📢 TTS: 文本 ──
TTS_TEXT=""
if [ -n "$TRANSCRIPT_PATH" ] && [ -f "$TRANSCRIPT_PATH" ]; then
    TTS_TEXT=$(python3 -c "
import json, re

with open('$TRANSCRIPT_PATH') as f:
    lines = f.readlines()

# 从后往前找最后一条 assistant 消息
for line in reversed(lines):
    try:
        msg = json.loads(line)
    except Exception:
        continue
    role = msg.get('role', '')
    if role != 'assistant':
        continue
    # assistant 消息的 content 可能是 string 或 list
    content = msg.get('content', '')
    if isinstance(content, list):
        texts = []
        for block in content:
            if isinstance(block, dict) and block.get('type') == 'text':
                texts.append(block.get('text', ''))
        content = '\n'.join(texts)
    elif not isinstance(content, str):
        continue
    # 提取 📢 TTS: 后面的文字
    m = re.search(r'📢 TTS:\s*(.+)$', content, re.MULTILINE)
    if m:
        text = m.group(1).strip()
        # 去掉行内多余的 --- 分隔符
        text = text.replace('---', '').strip()
        print(text)
        break
" 2>/dev/null)
fi

[ -z "$TTS_TEXT" ] && exit 0

# ── 3. 去重：检查 MCP speak_text 是否已播放过相同文本 ──
if [ -f "$MARKER_FILE" ]; then
    LAST=$(head -1 "$MARKER_FILE" 2>/dev/null)
    if [ "$LAST" = "$TTS_TEXT" ]; then
        exit 0  # 已播放，跳过
    fi
fi

# ── 4. 守护进程不可用时静默退出 ──
[ -S "$DAEMON_SOCK" ] || exit 0

# ── 5. 通过 Unix Socket 合成 + 阻塞播放 ──
"$PYTHON_BIN" -c "
import socket, json, subprocess, os

text = '''${TTS_TEXT}'''
sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.settimeout(60)
try:
    sock.connect('$DAEMON_SOCK')
    req = json.dumps({'text': text, 'speed': 0.85, 'pitch': 2})
    sock.sendall(req.encode())
    sock.shutdown(1)
    raw = b''
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        raw += chunk
    result = json.loads(raw.decode())
    if 'file' in result:
        subprocess.run(['afplay', result['file']],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            os.remove(result['file'])
        except OSError:
            pass
except Exception:
    pass
finally:
    sock.close()
" 2>/dev/null
