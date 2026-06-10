---
name: vier-tts
description: 🎙️ 薇儿语音引擎。将 Claude 回复实时合成为语音，支持声纹克隆、流式输出、Mac 本地推理。当 Master 说"薇儿说话"、"开始语音"、"开麦"、"听一下"、"tts"、"语音播报"时触发。
allowed-tools:
  - Bash
  - Read
  - Write
---

# 🎙️ 薇儿语音引擎 · vier-tts

## 项目概述

基于 Qwen3-TTS (0.6B) + GGML，在 Mac 本地运行纯 C++ 推理。声纹克隆让薇儿用自己的声音说话，流式输出实现首块 3s 延迟。

```
Claude 回复文本 → vier-tts engine → PCM 音频流 → macOS 播放
                         ↑
                    声纹缓存（一次提取，永久复用）
```

---

## 项目位置

```
/Users/clstmleng/Projects/vier-tts/
├── engine/src/          ← C++ 源码（qwen3-tts.cpp fork from Lunar-Astral-Agents）
├── engine/build/        ← 编译产物 libqwen3tts.dylib
├── models/              ← GGUF 模型文件 (~2GB，gitignored)
│   ├── qwen3-tts-0.6b-f16.gguf
│   └── qwen3-tts-tokenizer-f16.gguf
├── voice/
│   └── vier-reference.wav    ← 薇儿参考音频（录 30s）
├── scripts/
│   ├── tts_daemon.py         ← HTTP + WebSocket 流式服务（模型常驻）
│   └── tts_speak.py          ← 一句话 CLI：echo "text" | tts_speak
├── .gitignore
└── README.md
```

**源码备份**：`knowledge-base/learning/源码学习/qwen3-tts/`（18 个源文件 + CMake）

---

## 架构设计

```
┌──────────────────────────────────────────────────┐
│              vier-tts-daemon (Mac 常驻)            │
│                                                    │
│  启动时:                                           │
│    ① load models (2.7s, GGML Metal 后端)           │
│    ② extract + cache 薇儿声纹 (27s, 一次性)         │
│    ③ listen :19974                                 │
│                                                    │
│  POST /v1/tts           → 一次性合成 → WAV/b64     │
│  WS   /v1/tts/stream    → 流式合成 → PCM chunks    │
│  GET  /v1/health        → {"status":"ok"}          │
│  GET  /v1/stats         → 调用统计                  │
└──────────────────────────────────────────────────┘
         ↑ localhost:19974
         │
┌─ Claude 侧 ─────────────────────────────────────┐
│  tts_speak.py "Master~ 晚上好喵"                  │
│    → POST /v1/tts                                │
│    → 接收 WAV                                    │
│    → afplay /tmp/vier-speech.wav                 │
│                                                  │
│  流式模式:                                        │
│    → WS /v1/tts/stream                           │
│    → 每收到 chunk → 写入 named pipe               │
│    → ffplay 流式读取 → 实时播放                   │
└──────────────────────────────────────────────────┘
```

---

## 流式计算

### 首块延迟分析

```
Toknize  <1ms      ▏
Embed    cached     ▏ 声纹缓存到内存
Talker   ~2s       ████ 第一批 50 帧
Vocoder  ~0.3s     █
推送     <1ms      ▏
播放     ~50ms     ▏
───────────────────────
首块 ~2.5-3s 后开始发声
后续每 1s 推一块（50帧 ≈ 1s 音频）
```

### 分块策略

```
文本 "今天天气真好我们去公园吧"
  → Transformer 逐帧生成
  → 每攒够 50 帧 (~1s 音频) → Vocoder 解码 → callback 推送
  → 播放器: 第 1 块播完 → 自动接第 2 块 → ...
  → 块间 crossfade 20ms 消除拼接毛刺
```

---

## 使用方式

### 1. 启动语音引擎（一次）

```bash
# 首次：编译 + 下载模型 + 录音
cd /Users/clstmleng/Projects/vier-tts
python scripts/tts_daemon.py --setup

# 日常：只需启动守护进程
python scripts/tts_daemon.py --daemon
# → 模型常驻 3GB 内存，随时待命
```

### 2. 一句话合成

```bash
echo "Master~ 晚上好喵" | python scripts/tts_speak.py
# → 自动播放
```

### 3. Claude 自动语音（hook 集成）

在 `settings.local.json` 中配置 Stop hook：

```json
{
  "hooks": {
    "Stop": [
      {
        "type": "command",
        "command": "cat /tmp/vier-last-reply.txt | python /Users/clstmleng/Projects/vier-tts/scripts/tts_speak.py"
      }
    ]
  }
}
```

SessionStart hook 自动启动 daemon：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "",
        "hooks": [{
          "type": "command",
          "command": "curl -s http://127.0.0.1:19974/v1/health || python /Users/clstmleng/Projects/vier-tts/scripts/tts_daemon.py --daemon &"
        }]
      }
    ]
  }
}
```

---

## Python ctypes 调用链

```python
import ctypes

lib = ctypes.CDLL("engine/build/libqwen3tts.dylib")

# 初始化引擎
tts = lib.qwen3_tts_create(b"./models", 4)

# 提取声纹（一次）
embedding = (ctypes.c_float * 1024)()
emb_size = lib.qwen3_tts_extract_embedding_file(
    tts, b"./voice/vier-reference.wav", embedding, 1024)

# 流式合成 — 定义 callback
@ctypes.CFUNCTYPE(ctypes.c_int, 
    ctypes.POINTER(ctypes.c_float), ctypes.c_int32,
    ctypes.c_int32, ctypes.c_int, ctypes.c_void_p)
def stream_cb(samples, n_samples, sr, is_final, user_data):
    pcm = bytes(ctypes.cast(samples, ctypes.POINTER(ctypes.c_float * n_samples)).contents)
    # 写入播放队列...
    return 0

lib.qwen3_tts_synthesize_streaming_with_embedding(
    tts, c_text, embedding, emb_size, params, stream_cb, None, 50)
```

---

## 声纹录制指南

```bash
# 用 Mac 自带麦克风录 30 秒
# 内容：读一段日常对话，语气自然
say -o /tmp/vier-raw.aiff "Master~ 晚上好喵，薇儿今天也在努力写代码呢，数学笔记更新到极限与连续了，英语 sparring 还需要多多练习喵~"

# 或手动录音：
# QuickTime Player → 新建音频录制 → 保存为 vier-reference.wav
cp ~/Desktop/vier-reference.wav ~/Projects/vier-tts/voice/
```

---

## 依赖清单

| 层 | 依赖 | 安装方式 |
|:-----|:-----|:-----|
| C++ | CMake 3.14+, C++17 编译器 | `brew install cmake` |
| C++ | GGML + Metal | vendored 在 `engine/ggml/` |
| C++ | OpenMP (macOS) | `brew install libomp` |
| Python | ctypes + asyncio + websockets | 标准库，零额外依赖 |
| Python | sounddevice + soundfile | `pip install sounddevice soundfile` |
| 音频 | macOS CoreAudio | 系统自带 |

---

## 待实现 · 按优先级

| # | 任务 | 依赖 |
|:--|:-----|:-----|
| 1 | 编译 GGML + libqwen3tts.dylib | CMake 修复 |
| 2 | 下载/转换 GGUF 模型 | HuggingFace 账号 |
| 3 | 录音 + 提取声纹 | 麦克风 |
| 4 | `tts_daemon.py` 基础版（POST /v1/tts） | #1-3 |
| 5 | `tts_speak.py` 调试用脚本 | #4 |
| 6 | Hook 集成（自动播报） | #5 |
| 7 | WebSocket 流式 + 块播放器 | #4 |
| 8 | 3050 LAN 服务端 | #1-3 在 Linux 上 |

---

## Quick Reference

```bash
# 编译
cd /Users/clstmleng/Projects/vier-tts/engine
cmake -S ggml -B ggml/build -DGGML_METAL=ON && cmake --build ggml/build -j8
cmake -S . -B build && cmake --build build -j8

# 启动
python scripts/tts_daemon.py --daemon        # 后台守护
python scripts/tts_daemon.py --setup          # 首次初始化

# 说话
echo "测试" | python scripts/tts_speak.py
python scripts/tts_speak.py "Master~ 数学时间到啦"

# 健康检查
curl http://127.0.0.1:19974/v1/health

# 源码学习
# knowledge-base/learning/源码学习/qwen3-tts/
```
