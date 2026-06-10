#!/usr/bin/env python3
"""
🎙️ 薇儿语音提取器 · TTS Extract
由 Claude Code Stop hook 调用，从 transcript 中提取 <!--speak--> 标记的对话，
清洗颜文字后送入 TTS 引擎合成语音并播放。

用法：由 Stop hook 自动触发，也可手动测试
  echo '{"transcript_path":"/path/to/transcript.jsonl"}' | python3 tts-extract.py
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# ── 路径 ──────────────────────────────────
TTS_SCRIPT = "/Users/clstmleng/Projects/vier-tts/scripts/tts_synthesize.py"
LOG_FILE = "/tmp/vier-tts-hook.log"
LOCK_FILE = "/tmp/vier-tts-tts.lock"
TRANSCRIPT_DIR = "/Users/clstmleng/.claude/projects/-Users-clstmleng-Projects-claude-launcher"


def log(msg: str):
    """写入日志"""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a") as f:
        f.write(f"[{ts}] {msg}\n")


def extract_speak_blocks(text: str) -> list[str]:
    """从文本中提取所有 <!--speak-->...<!--/speak--> 内容 (兼容 </speak> 变体)"""
    pattern = r"<!--speak-->(.*?)(?:<!--/speak-->|</speak>)"
    return re.findall(pattern, text, re.DOTALL)


def strip_kaomoji(text: str) -> str:
    """
    清洗颜文字，保留可朗读的中文、英文、数字、标点。

    允许的字符：
    - 中文汉字 (CJK Unified Ideographs)
    - 中文标点 。，、！？：；「」『』【】《》（）…—～
    - 拉丁字母 a-zA-Z
    - 数字 0-9
    - 常用符号 ~ （拉长音）
    - 空白字符
    """
    allowed = re.compile(
        r"[一-鿿"    # 中文汉字
        r"a-zA-Z0-9"         # 英文字母 + 数字
        r"。，、！？：；…—～~"   # 中文标点 + 波浪号
        r"「」『』【】《》（）"    # 中文括号
        r"'"                  # 英文撇号 (don't, Let's)
        r"\s"                 # 空白
        r"]"
    )
    cleaned = "".join(c for c in text if allowed.match(c))
    # 合并多余空白
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def get_last_assistant_text(transcript_path: str) -> str | None:
    """从 transcript JSONL 中提取最后一条包含 <!--speak--> 标记的 assistant 文本回复。
    优先返回有 speak 标记的最后一条；若无 speak 标记则返回最后一次有文本的消息。"""
    if not os.path.exists(transcript_path):
        log(f"❌ transcript 不存在: {transcript_path}")
        return None

    last_speak_text = None   # 最后一条含 speak 的文本
    last_any_text = None     # 最后一条任何文本
    try:
        with open(transcript_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if entry.get("type") != "assistant":
                    continue

                msg = entry.get("message", {})
                if not isinstance(msg, dict):
                    continue

                content = msg.get("content", [])
                if not isinstance(content, list):
                    continue

                # 收集所有 text 块（跳过 thinking / tool_use）
                texts = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        texts.append(block.get("text", ""))

                if texts:
                    combined = "\n".join(texts)
                    last_any_text = combined
                    if "<!--speak-->" in combined:
                        last_speak_text = combined

        # 优先返回含 speak 标记的文本
        return last_speak_text if last_speak_text else last_any_text
    except Exception as e:
        log(f"❌ 读取 transcript 失败: {e}")
        return None


def ensure_daemon_ready(timeout: float = 10.0) -> bool:
    """轮询 daemon /health 直到 engine 就绪，超时返回 False"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            proc = subprocess.run(
                ["curl", "-s", "--max-time", "2", "http://127.0.0.1:19974/health"],
                capture_output=True, text=True, timeout=3,
            )
            if proc.returncode == 0 and proc.stdout:
                health = json.loads(proc.stdout)
                if health.get("engine") == "loaded":
                    log(f"🐇 daemon 已就绪 (uptime={health.get('uptime', 0):.0f}s)")
                    return True
                log(f"⏳ daemon 引擎状态: {health.get('engine')}，等待中...")
        except Exception:
            log("⏳ daemon 尚未启动，等待中...")
        time.sleep(1.0)
    return False


def tts_speak(text: str):
    """后台执行 TTS 合成 + 播放，优先走 daemon，不可用时回退到直接合成"""
    text = text.strip()
    if not text:
        return

    log(f"🎙️ 开始合成 ({len(text)} 字符): {text[:80]}...")

    # ── 尝试 daemon（HTTP） ──
    try:
        if not ensure_daemon_ready(timeout=10.0):
            raise TimeoutError("daemon 就绪超时")
        # curl 子进程 + stdin 管道，fork 环境下更可靠
        # daemon 合成需 20-25s，timeout 设 120s（fork 子进程不会阻塞 hook 管线）
        proc = subprocess.run(
            ["curl", "-s", "--max-time", "120",
             "-X", "POST", "--data-binary", "@-",
             "http://127.0.0.1:19974/speak"],
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=130,
        )
        if proc.returncode == 0 and proc.stdout:
            result = json.loads(proc.stdout)
            if result.get("ok"):
                log(f"🐇 daemon 合成完成: {result.get('duration', 0)}s")
                return
            else:
                log(f"⚠️ daemon 返回错误: {result.get('error')}, 回退直接合成")
        else:
            log(f"🔌 daemon 不可用 (curl rc={proc.returncode}), 回退直接合成")
    except Exception as e:
        log(f"🔌 daemon 不可用 ({e}), 回退直接合成")

    # ── 回退：直接调用 tts_synthesize.py ──
    try:
        proc = subprocess.Popen(
            [sys.executable, TTS_SCRIPT, "--no-play", "-o", "/tmp/vier-tts-output.wav"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout, stderr = proc.communicate(input=text, timeout=120)
        if proc.returncode != 0:
            log(f"❌ 直接合成失败: {stderr[:200]}")
            return

        subprocess.run(
            ["afplay", "/tmp/vier-tts-output.wav"],
            timeout=60,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        log("🐢 直接合成 + 播放完毕")
    except subprocess.TimeoutExpired:
        proc.kill()
        log("⏰ 直接合成超时")
    except Exception as e:
        log(f"❌ 直接合成异常: {e}")


def main():
    # ── 防并发锁：上一句还在播就跳过 ──
    if os.path.exists(LOCK_FILE):
        try:
            lock_age = time.time() - os.path.getmtime(LOCK_FILE)
            if lock_age < 60:  # 60 秒内视为还在播放
                log(f"🔒 锁仍有效 ({lock_age:.0f}s 前)，跳过")
                sys.exit(0)
        except OSError:
            pass
        # 锁过期，清除
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass

    # ── 解析 Stop hook 的 stdin JSON ──
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError):
        hook_input = {}

    # 防止递归
    if hook_input.get("stop_hook_active"):
        sys.exit(0)

    transcript_path = hook_input.get("transcript_path", "")

    # 如果未提供 transcript_path，尝试用 session_id 拼
    if not transcript_path:
        session_id = hook_input.get("session_id", "")
        if session_id:
            transcript_path = os.path.join(TRANSCRIPT_DIR, f"{session_id}.jsonl")

    if not transcript_path or not os.path.exists(transcript_path):
        log(f"❌ 未找到 transcript: {transcript_path}")
        sys.exit(0)

    # ── 提取最后一轮 assistant 文本 ──
    text = get_last_assistant_text(transcript_path)
    if not text:
        log("ℹ️ 无 assistant 文本回复")
        sys.exit(0)

    # ── 提取 speak 块 ──
    blocks = extract_speak_blocks(text)
    if not blocks:
        log("ℹ️ 无 speak 标记")
        sys.exit(0)

    # ── 清洗颜文字 ──
    cleaned_blocks = []
    for i, block in enumerate(blocks):
        cleaned = strip_kaomoji(block)
        if cleaned:
            cleaned_blocks.append(cleaned)
            log(f"📝 块[{i}]: {len(block)} → {len(cleaned)} 字符 (清洗后)")

    if not cleaned_blocks:
        log("ℹ️ 清洗后为空")
        sys.exit(0)

    speak_text = "\n".join(cleaned_blocks)
    log(f"📝 共 {len(blocks)} 块 → {len(speak_text)} 字符待朗读")

    # ── 写锁 + 后台 fork 执行 TTS ──
    with open(LOCK_FILE, "w") as f:
        f.write(str(time.time()))

    pid = os.fork()
    if pid == 0:
        # 子进程：执行 TTS + 播放 + 释放锁
        tts_speak(speak_text)
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass
        sys.exit(0)
    else:
        log(f"🚀 后台 TTS PID={pid}")


if __name__ == "__main__":
    main()
