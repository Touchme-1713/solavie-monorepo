#!/usr/bin/env python3
"""🎤 TTS Stop Hook — 从回复中提取 📢 TTS: 文本，通过守护进程朗读

- 兜底机制：无论 speak_text 是否被调用，hook 保证出声
- 去重：与 speak_text 共享 /tmp/claude-tts-last-text 标记
"""
import json
import os
import re
import socket
import subprocess
import sys

DAEMON_SOCK = "/tmp/claude-tts.sock"
MARKER_FILE = "/tmp/claude-tts-last-text"


def main():
    # 1. 守护进程不可用 → 静默退出
    if not os.path.exists(DAEMON_SOCK):
        return

    # 2. 从 stdin 解析 transcript_path
    transcript_path = ""
    try:
        data = json.load(sys.stdin)
        transcript_path = data.get("transcript_path", "")
    except Exception:
        pass

    if not transcript_path or not os.path.isfile(transcript_path):
        return

    # 3. 提取最后一条 assistant 消息中的 📢 TTS: 文本
    tts_text = ""
    try:
        with open(transcript_path) as f:
            lines = f.readlines()
        for line in reversed(lines):
            try:
                msg = json.loads(line)
            except Exception:
                continue
            # 适配两种 transcript 格式:
            #   A) 嵌套: {type:"assistant", message:{role:"assistant", content:[...]}}
            #   B) 平铺: {role:"assistant", content:"..."}
            inner = msg.get("message", msg)
            if inner.get("role") != "assistant":
                continue
            content = inner.get("content", "")
            if isinstance(content, list):
                content = "\n".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text"
                )
            if not isinstance(content, str):
                continue
            m = re.search(r"📢 TTS:\s*(.+)$", content, re.MULTILINE)
            if m:
                tts_text = m.group(1).strip()
                tts_text = tts_text.replace("---", "").strip()
                break
    except Exception:
        return

    if not tts_text:
        return

    # 4. 去重：MCP speak_text 已播放过相同文本 → 跳过
    try:
        with open(MARKER_FILE) as f:
            last = f.read().strip()
        if last == tts_text:
            return
    except Exception:
        pass

    # 5. 通过 Unix Socket 合成 + 阻塞播放
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(60)
        sock.connect(DAEMON_SOCK)
        req = json.dumps({"text": tts_text, "speed": 0.85, "pitch": 2})
        sock.sendall(req.encode())
        sock.shutdown(socket.SHUT_WR)
        raw = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            raw += chunk
        result = json.loads(raw.decode())
        if "file" in result:
            # 写入去重标记
            try:
                with open(MARKER_FILE, "w") as f:
                    f.write(tts_text)
            except OSError:
                pass
            subprocess.run(
                ["afplay", result["file"]],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                os.remove(result["file"])
            except OSError:
                pass
    except Exception:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
