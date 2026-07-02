#!/usr/bin/env python3
"""
solavie-vision-mcp — MiniMax M3 + Image-01 多模态图像 MCP Server
=================================================================
通过 MCP stdio 协议暴露图像工具给 Claude Code。
对话归 DeepSeek（性格不动），视觉+生成归 MiniMax（只干活不聊天）。

工具：
  - analyze_image   通用图片分析    (MiniMax M3)
  - ocr_image       提取图片文字    (MiniMax M3)
  - analyze_ui      UI 截图分析     (MiniMax M3)
  - generate_image  文生图          (Image-01)
  - image_to_image  图生图/人物参考  (Image-01)
  - speak_text      TTS 语音朗读     (本地 Kokoro 优先 → MiniMax fallback)
"""

import base64
import json
import os
import socket
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

import httpx
from mcp.server.fastmcp import FastMCP
from openai import APIStatusError, OpenAI

# ── 配置 ─────────────────────────────────────────────────

MINIMAX_KEY = os.environ.get("MINIMAX_KEY", "")
MINIMAX_BASE_URL = os.environ.get(
    "MINIMAX_BASE_URL",
    "https://api.minimaxi.com/v1"
)
VISION_MODEL_ID = "MiniMax-M3"
IMAGE_GEN_MODEL_ID = "image-01"
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
# 生成图片存放目录
OUTPUT_DIR = Path.home() / ".claude" / "vision-output"
TTS_DIR = OUTPUT_DIR / "tts"

# ── TTS 配置 (MiniMax Speech-2.8) ─────────────────────────
TTS_MODEL = "speech-2.8-hd"
TTS_SAMPLE_RATE = 32000
TTS_FORMAT = "mp3"
TTS_BITRATE = 128000

TTS_VOICES = {
    "shaonv":            "female-shaonv-jingpin",   # 少女精品 ← 薇儿默认
    "yujie":             "female-yujie-jingpin",    # 御姐精品
    "chengshu":          "female-chengshu",         # 成熟女性
    "xuejie":            "danya_xuejie",            # 淡雅学姐
    "zhuchi":            "presenter_female",        # 女主持人
    "youshengshu":       "audiobook_female_1",      # 有声书女声
}
TTS_DEFAULT_VOICE = "female-shaonv-jingpin"
TTS_EMOTIONS = ["happy", "sad", "angry", "calm", "fearful", "surprised"]
TTS_MAX_AGE_HOURS = 24  # 旧文件存活上限

# ── 本地 Kokoro TTS (默认优先) ────────────────────────────

KOKORO_VENV_PYTHON = str(
    Path.home() / "kokoro-venv" / "bin" / "python3"
)
KOKORO_CLI = str(
    Path.home() / "Models" / "Kokoro-ONNX-service" / "tts_cli.py"
)


def _call_local_tts(text: str, speed: float, pitch: int) -> dict | None:
    """调用本地 Kokoro TTS CLI，成功返回 dict，失败返回 None"""
    try:
        proc = subprocess.run(
            [KOKORO_VENV_PYTHON, KOKORO_CLI],
            input=json.dumps({"text": text, "speed": speed, "pitch": pitch}),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            return None
        result = json.loads(proc.stdout)
        if "error" in result:
            return None
        return result  # {"file": "...", "duration": ..., "speed": ..., "pitch": ...}
    except Exception:
        return None


def _call_tts_daemon(text: str, speed: float = 0.85, pitch: int = 2) -> dict | None:
    """通过 Unix Socket 连接 TTS 守护进程，成功返回 dict，失败返回 None"""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(30)  # 合成 + 模型加载可能需几秒
    try:
        sock.connect("/tmp/claude-tts.sock")
        req = json.dumps({"text": text, "speed": speed, "pitch": pitch})
        sock.sendall(req.encode())
        sock.shutdown(socket.SHUT_WR)

        raw = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            raw += chunk

        result = json.loads(raw.decode())
        if "error" in result:
            return None
        return result
    except Exception:
        return None
    finally:
        try:
            sock.close()
        except OSError:
            pass

# ── MCP 实例 ─────────────────────────────────────────────

mcp = FastMCP("solavie-vision")

# ── 辅助函数 ─────────────────────────────────────────────

MIME_MAP = {
    ".png":  "image/png",
    ".jpg":  "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif":  "image/gif",
    ".bmp":  "image/bmp",
}

ASPECT_RATIOS = ["1:1", "16:9", "4:3", "3:2", "2:3", "3:4", "9:16", "21:9"]


def get_mime_type(image_path: str) -> str:
    """根据扩展名推断 MIME 类型"""
    ext = Path(image_path).suffix.lower()
    mime = MIME_MAP.get(ext)
    if not mime:
        raise ValueError(
            f"不支持的图片格式: {ext}。"
            f"支持的格式: {', '.join(MIME_MAP.keys())}"
        )
    return mime


def encode_image(image_path: str) -> tuple[str, str]:
    """读取图片文件，返回 (base64_data, mime_type)"""
    path = Path(image_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"图片文件不存在: {path}")

    file_size = path.stat().st_size
    if file_size > MAX_FILE_SIZE:
        raise ValueError(
            f"图片文件过大: {file_size / 1024 / 1024:.1f} MB，"
            f"上限为 {MAX_FILE_SIZE / 1024 / 1024:.0f} MB"
        )

    mime_type = get_mime_type(str(path))

    with open(path, "rb") as f:
        b64_data = base64.b64encode(f.read()).decode("utf-8")

    return b64_data, mime_type


# ── Vision API (MiniMax M3) ──────────────────────────────

def call_vision_api(
    b64_data: str,
    mime_type: str,
    prompt: str,
    detail: str = "default",
) -> str:
    """调用 MiniMax M3 视觉 API"""
    if not MINIMAX_KEY:
        raise RuntimeError(
            "环境变量 MINIMAX_KEY 未设置，请在 settings.json 的 env 块中配置"
        )

    client = OpenAI(
        base_url=MINIMAX_BASE_URL,
        api_key=MINIMAX_KEY,
    )

    image_url = f"data:{mime_type};base64,{b64_data}"

    response = client.chat.completions.create(
        model=VISION_MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url,
                            "detail": detail,
                        },
                    },
                ],
            }
        ],
        max_completion_tokens=2000,
    )

    return response.choices[0].message.content or "（MiniMax M3 未返回内容）"


def safe_vision_call(
    image_path: str,
    prompt: str,
    detail: str = "default",
) -> str:
    """包装 call_vision_api，统一错误处理"""
    try:
        b64_data, mime_type = encode_image(image_path)
        result = call_vision_api(b64_data, mime_type, prompt, detail)
        return result
    except FileNotFoundError as e:
        return f"❌ {e}"
    except ValueError as e:
        return f"❌ {e}"
    except RuntimeError as e:
        return f"❌ {e}"
    except APIStatusError as e:
        code = e.status_code
        msg_lower = str(e).lower()
        if code == 402 or "balance" in msg_lower or "insufficient" in msg_lower:
            return "❌ MiniMax 余额不足啦，Master 该充值了喵～ 💸"
        if code == 429 or "rate" in msg_lower:
            return "❌ API 调用太频繁，稍等片刻再试喵～ ⏳"
        if code == 401 or "unauthorized" in msg_lower or "key" in msg_lower:
            return "❌ API Key 无效，检查一下环境变量 MINIMAX_KEY？ 🔑"
        if code == 400:
            return f"❌ 请求参数有误 [{code}]: {e.message}"
        return f"❌ MiniMax API 错误 [{code}]: {e.message}"
    except Exception as e:
        return f"❌ MiniMax API 调用失败: {e}"


# ── Image Generation API (Image-01) ──────────────────────

IMAGE_GEN_URL = "https://api.minimaxi.com/v1/image_generation"


def call_image_generation(
    prompt: str,
    aspect_ratio: str = "1:1",
    n: int = 1,
    seed: int | None = None,
    subject_reference: dict | None = None,
) -> dict:
    """调用 MiniMax Image-01 图片生成 API。返回原始 JSON 响应。"""
    if not MINIMAX_KEY:
        raise RuntimeError(
            "环境变量 MINIMAX_KEY 未设置，请在 settings.json 的 env 块中配置"
        )

    if n < 1 or n > 9:
        raise ValueError(f"生成张数 n 必须在 1~9 之间，收到: {n}")

    payload = {
        "model": IMAGE_GEN_MODEL_ID,
        "prompt": prompt[:1500],
        "aspect_ratio": aspect_ratio,
        "n": n,
        "prompt_optimizer": True,
        "response_format": "url",
    }

    if seed is not None:
        payload["seed"] = seed

    if subject_reference is not None:
        payload["subject_reference"] = [subject_reference]

    headers = {
        "Authorization": f"Bearer {MINIMAX_KEY}",
        "Content-Type": "application/json",
    }

    with httpx.Client(timeout=120) as client:
        resp = client.post(IMAGE_GEN_URL, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    base_resp = data.get("base_resp", {})
    if base_resp.get("status_code", -1) != 0:
        raise RuntimeError(
            f"MiniMax 图片生成失败: {base_resp.get('status_msg', '未知错误')}"
        )

    return data


def download_images(data: dict) -> list[str]:
    """从 API 响应中下载图片到本地，返回本地路径列表"""
    image_urls = data.get("data", {}).get("image_urls", [])
    if not image_urls:
        return []

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    saved_paths = []
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    with httpx.Client(timeout=60) as client:
        for i, url in enumerate(image_urls):
            try:
                resp = client.get(url)
                resp.raise_for_status()

                ext = ".png"
                content_type = resp.headers.get("content-type", "")
                if "jpeg" in content_type or "jpg" in content_type:
                    ext = ".jpg"
                elif "webp" in content_type:
                    ext = ".webp"

                filename = f"gen_{timestamp}_{i+1:02d}_{uuid.uuid4().hex[:6]}{ext}"
                filepath = OUTPUT_DIR / filename
                filepath.write_bytes(resp.content)
                saved_paths.append(str(filepath))
            except Exception as e:
                saved_paths.append(f"❌ 下载第 {i+1} 张失败: {e}")

    return saved_paths


# ── TTS API (MiniMax Speech-2.8) ──────────────────────────

def _cleanup_old_tts():
    """删掉超过 TTS_MAX_AGE_HOURS 的旧音频文件"""
    if not TTS_DIR.exists():
        return
    cutoff = datetime.now().timestamp() - TTS_MAX_AGE_HOURS * 3600
    for f in TTS_DIR.glob("tts_*.mp3"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def call_tts_api(
    text: str,
    voice_id: str = TTS_DEFAULT_VOICE,
    speed: float = 1.0,
    emotion: str | None = None,
) -> bytes:
    """调用 MiniMax Speech-2.8，返回 mp3 音频字节"""
    if not MINIMAX_KEY:
        raise RuntimeError(
            "环境变量 MINIMAX_KEY 未设置，请在 settings.json 的 env 块中配置"
        )

    voice_setting: dict = {
        "voice_id": voice_id,
        "speed": speed,
    }
    if emotion:
        voice_setting["emotion"] = emotion

    payload = {
        "model": TTS_MODEL,
        "text": text,
        "stream": False,
        "voice_setting": voice_setting,
        "audio_setting": {
            "sample_rate": TTS_SAMPLE_RATE,
            "format": TTS_FORMAT,
            "bitrate": TTS_BITRATE,
        },
    }

    headers = {
        "Authorization": f"Bearer {MINIMAX_KEY}",
        "Content-Type": "application/json",
    }

    tts_url = f"{MINIMAX_BASE_URL}/t2a_v2"

    with httpx.Client(timeout=60) as client:
        resp = client.post(tts_url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    base_resp = data.get("base_resp", {})
    if base_resp.get("status_code", -1) != 0:
        raise RuntimeError(
            f"TTS 合成失败: {base_resp.get('status_msg', '未知错误')}"
        )

    hex_audio = data.get("data", {}).get("audio", "")
    if not hex_audio:
        raise RuntimeError("TTS API 未返回音频数据")

    return bytes.fromhex(hex_audio)


# ── MCP 工具定义 ─────────────────────────────────────────

# ═══ 视觉分析工具 ═══

@mcp.tool()
def analyze_image(
    image_path: str,
    prompt: str = "请详细描述这张图片的内容，包括场景、物体、人物、颜色、文字等所有可见元素。",
) -> str:
    """分析图片内容，支持自定义分析提示词。

    参数:
        image_path: 图片文件的绝对路径，支持 PNG/JPG/WebP/GIF/BMP
        prompt: 自定义分析提示词（可选），
                默认会全面描述图片内容
    """
    return safe_vision_call(image_path, prompt, detail="default")


@mcp.tool()
def ocr_image(image_path: str) -> str:
    """提取图片中的文字（OCR 光学字符识别）。

    参数:
        image_path: 图片文件的绝对路径，支持 PNG/JPG/WebP/GIF/BMP
    """
    prompt = (
        "请提取这张图片中的所有文字内容。"
        "请保留原始文字的排版结构（段落、标题、列表等）。"
        "如果有表格，请用 Markdown 表格格式输出。"
        "直接输出文字内容，不要加额外说明。"
    )
    return safe_vision_call(image_path, prompt, detail="high")


@mcp.tool()
def analyze_ui(image_path: str) -> str:
    """分析 UI 截图，识别界面布局、组件和交互元素。

    参数:
        image_path: UI 截图的绝对路径，支持 PNG/JPG/WebP/GIF/BMP
    """
    prompt = (
        "你是一个专业的 UI/UX 分析师。请对这张界面截图进行结构化分析：\n\n"
        "1. **整体布局**: 描述页面的主要区域划分（如顶栏、侧栏、内容区、底栏）\n"
        "2. **组件清单**: 列出可见的 UI 组件（按钮、输入框、下拉菜单、表格、卡片等）\n"
        "3. **交互元素**: 识别可点击/可交互的元素及其位置\n"
        "4. **视觉层级**: 分析字体大小、颜色、间距的层级关系\n"
        "5. **状态信息**: 注意任何高亮、选中、禁用、错误等状态\n"
        "6. **潜在问题**: 如果有布局错乱、对齐问题、可读性问题请指出\n\n"
        "请用 Markdown 格式输出，层级清晰。"
    )
    return safe_vision_call(image_path, prompt, detail="high")


# ═══ TTS 语音朗读工具 ═══

@mcp.tool()
def speak_text(
    text: str,
    voice_id: str = "shaonv",
    speed: float = 1.0,
    emotion: str | None = None,
    use_local: bool = True,
) -> str:
    """让薇儿用语音读出指定文本（本地 Kokoro 优先 → MiniMax fallback）。

    参数:
        text: 需要朗读的文本内容（最长 2000 字）
        voice_id: MiniMax 音色（use_local=False 时生效）
                  shaonv(少女)/yujie(御姐)/chengshu(成熟女)/
                  xuejie(淡雅学姐)/zhuchi(女主持)/youshengshu(有声书)
        speed: 语速 0.5~2.0，默认 1.0
        emotion: MiniMax 情感，仅 use_local=False 时生效
        use_local: 默认 True 用本地 Kokoro TTS (af_heart english)，
                   False 强制走 MiniMax API

    返回: 音频文件路径与参数信息
    """
    # 空文本检查
    if not text or not text.strip():
        return "❌ 文本为空，薇儿没什么可读的喵～"

    # ── 本地 Kokoro 守护进程优先 ──
    if use_local:
        result = _call_tts_daemon(text, speed=speed, pitch=2)
        if result is not None:
            filepath = result["file"]
            duration = result["duration"]
            # 阻塞播放 + 播完清理（保证串行，防止音频重叠）
            subprocess.run(
                ["afplay", filepath],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                os.remove(filepath)
            except OSError:
                pass
            # 去重标记：告知 Stop Hook 此文本已播放
            try:
                with open("/tmp/claude-tts-last-text", "w") as f:
                    f.write(text)
            except OSError:
                pass
            lines = [
                "🔊 薇儿正在朗读喵～（本地 Kokoro TTS）",
                f"📝 内容: {text[:80]}{'...' if len(text) > 80 else ''}",
                f"🎤 声线: af_heart  ⚡ 语速: {speed}x  🎵 升调: +2 st",
                f"⏱ 约 {duration:.1f}s  📁 {filepath}",
            ]
            return "\n".join(lines)
        # 守护进程未运行 → 菜单栏已静音
        return "🔇 TTS 已静音（菜单栏 Toggle 关闭）"

    # ── MiniMax fallback ──
    # 校验音色
    voice_name = TTS_VOICES.get(voice_id)
    if not voice_name:
        return f"❌ 不支持的音色: {voice_id}。可选: {', '.join(TTS_VOICES.keys())}"

    # 校验语速
    if speed < 0.5 or speed > 2.0:
        return f"❌ 语速范围 0.5~2.0，收到: {speed}"

    # 校验情感
    if emotion is not None and emotion not in TTS_EMOTIONS:
        return f"❌ 不支持的情感: {emotion}。可选: {', '.join(TTS_EMOTIONS)}"

    # 文本长度限制
    if len(text) > 2000:
        text = text[:1997] + "..."

    try:
        audio_bytes = call_tts_api(
            text=text,
            voice_id=voice_name,
            speed=speed,
            emotion=emotion,
        )

        TTS_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"tts_{timestamp}_{uuid.uuid4().hex[:6]}.mp3"
        filepath = TTS_DIR / filename
        filepath.write_bytes(audio_bytes)

        # 阻塞播放 + 播完清理
        subprocess.run(
            ["afplay", str(filepath)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            os.remove(filepath)
        except OSError:
            pass

        # 顺便清理超过 24h 的旧文件（防止僵尸残留）
        _cleanup_old_tts()

        # 估算时长 (CBR mp3)
        duration = len(audio_bytes) * 8 / TTS_BITRATE
        emotion_display = emotion if emotion else "默认"
        lines = [
            "🔊 薇儿正在朗读喵～（MiniMax TTS）",
            f"📝 内容: {text[:80]}{'...' if len(text) > 80 else ''}",
            f"🎤 音色: {voice_id}  ⚡ 语速: {speed}x  🎭 情感: {emotion_display}",
            f"⏱ 约 {duration:.1f}s  📁 {filepath}",
        ]
        return "\n".join(lines)

    except RuntimeError as e:
        return f"❌ {e}"
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 402:
            return "❌ MiniMax 余额不足啦，Master 该充值了喵～ 💸"
        if code == 429:
            return "❌ API 调用太频繁，稍等片刻再试喵～ ⏳"
        if code == 401:
            return "❌ API Key 无效，检查一下环境变量 MINIMAX_KEY？ 🔑"
        return f"❌ TTS API HTTP 错误 [{code}]"
    except Exception as e:
        return f"❌ TTS 调用失败: {e}"


# ═══ 图片生成工具 🔒 已锁定（积分太贵）═══
# 以后需要时取消注释即可恢复

# @mcp.tool()
# def generate_image(
#     prompt: str,
#     aspect_ratio: str = "1:1",
#     n: int = 1,
#     seed: int | None = None,
# ) -> str:
#     """使用 MiniMax Image-01 文生图。生成图片自动下载到本地。
#
#     参数:
#         prompt: 图片描述（中文/英文，最长1500字）
#         aspect_ratio: 画幅比例 (1:1/16:9/4:3/3:2/2:3/3:4/9:16/21:9)，默认 1:1
#         n: 生成张数 (1~9)，默认 1
#         seed: 随机种子（可复现相同结果），可选
#
#     返回: 生成结果摘要 + 本地保存路径
#     """
#     if aspect_ratio not in ASPECT_RATIOS:
#         return f"❌ 不支持的画幅: {aspect_ratio}。可选: {', '.join(ASPECT_RATIOS)}"
#
#     try:
#         data = call_image_generation(
#             prompt=prompt,
#             aspect_ratio=aspect_ratio,
#             n=n,
#             seed=seed,
#         )
#
#         image_urls = data.get("data", {}).get("image_urls", [])
#         n_requested = len(image_urls)
#
#         saved_paths = download_images(data)
#
#         success = sum(1 for p in saved_paths if not p.startswith("❌"))
#         failed = len(saved_paths) - success
#
#         lines = [
#             f"🖼️ MiniMax Image-01 生成完毕",
#             f"📝 Prompt: {prompt[:200]}{'...' if len(prompt) > 200 else ''}",
#             f"📐 画幅: {aspect_ratio}",
#             f"✅ 成功: {success} 张 | ❌ 失败: {failed} 张",
#             f"",
#             f"📁 保存路径:",
#         ]
#         for i, p in enumerate(saved_paths, 1):
#             lines.append(f"  [{i}] {p}")
#         lines.append(f"")
#         lines.append(f"⚠️ 注: API 返回的 URL 24小时过期，图片已下载到本地。")
#         lines.append(f"💸 本次约 $0.{max(success, 1):02d}")
#
#         return "\n".join(lines)
#
#     except ValueError as e:
#         return f"❌ {e}"
#     except RuntimeError as e:
#         return f"❌ {e}"
#     except Exception as e:
#         return f"❌ MiniMax 图片生成失败: {e}"


# @mcp.tool()
# def image_to_image(
#     image_path: str,
#     prompt: str,
#     aspect_ratio: str = "1:1",
#     n: int = 1,
# ) -> str:
#     """图生图：上传参考图 + 描述，生成新图片。支持人物特征保持。
#
#     参数:
#         image_path: 参考图片的绝对路径（用于人物参考 / 风格参考）
#         prompt: 生成描述（中文/英文，最长1500字）
#         aspect_ratio: 画幅比例，默认 1:1
#         n: 生成张数 (1~9)，默认 1
#
#     返回: 生成结果摘要 + 本地保存路径
#     """
#     if aspect_ratio not in ASPECT_RATIOS:
#         return f"❌ 不支持的画幅: {aspect_ratio}。可选: {', '.join(ASPECT_RATIOS)}"
#
#     try:
#         b64_data, mime_type = encode_image(image_path)
#     except (FileNotFoundError, ValueError) as e:
#         return f"❌ {e}"
#
#     try:
#         data = call_image_generation(
#             prompt=prompt,
#             aspect_ratio=aspect_ratio,
#             n=n,
#             subject_reference={
#                 "type": "character",
#                 "image_file": f"data:{mime_type};base64,{b64_data}",
#             },
#         )
#
#         image_urls = data.get("data", {}).get("image_urls", [])
#         saved_paths = download_images(data)
#
#         success = sum(1 for p in saved_paths if not p.startswith("❌"))
#         failed = len(saved_paths) - success
#
#         lines = [
#             f"🖼️ MiniMax Image-01 图生图完毕",
#             f"📎 参考图: {image_path}",
#             f"📝 Prompt: {prompt[:200]}{'...' if len(prompt) > 200 else ''}",
#             f"📐 画幅: {aspect_ratio}",
#             f"✅ 成功: {success} 张 | ❌ 失败: {failed} 张",
#             f"",
#             f"📁 保存路径:",
#         ]
#         for i, p in enumerate(saved_paths, 1):
#             lines.append(f"  [{i}] {p}")
#         lines.append(f"")
#         lines.append(f"💸 本次约 $0.{max(success, 1):02d}")
#
#         return "\n".join(lines)
#
#     except ValueError as e:
#         return f"❌ {e}"
#     except RuntimeError as e:
#         return f"❌ {e}"
#     except Exception as e:
#         return f"❌ MiniMax 图片生成失败: {e}"


# ── 入口 ─────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run()
