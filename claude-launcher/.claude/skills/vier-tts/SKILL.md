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

## 编译过程（已完成 ✅ · 2026-06-10）

### 依赖与环境

```bash
# 必须安装的工具链
brew install cmake libomp

# Mac: Apple M2, Metal GPU, arm64
# GGML vendored: engine/ggml/
```

### CMake 修复要点（5 处 macOS 改造）

1. **架构兼容**：移除 x86-only `-march=x86-64 -mno-avx512*` → macOS 用 `-O3`
2. **OpenMP**：macOS brew libomp 路径 `/opt/homebrew/opt/libomp/lib/libomp.dylib`
3. **CoreML**：`coreml_code_predictor_stub.cpp` → `.mm` + ARC 框架链接
4. **GGML 库名**：`.a` → `.dylib`（macOS 产动态库）
5. **符号可见性**：`CXX_VISIBILITY_PRESET hidden` → `default`（导出 C API）

### 编译结果

```bash
cmake -S ggml -B ggml/build -DGGML_METAL=ON
cmake --build ggml/build -j8
cmake -S . -B build
cmake --build build -j8
# → build/qwen3tts.0.1.0.dylib  752KB  arm64
# → 14 个 C API 符号全导出 (_qwen3_tts_*)
```

### 引擎加载实测

| 阶段 | 耗时 | 内存 |
|:-----|:---:|:---:|
| Tokenizer | 405ms | 71MB |
| Transformer (28层) | 7.6s | 1.82GB |
| Vocoder | 1.2s | 2.12GB |
| **引擎总加载** | **9.2s** | **2.12GB** |
| 运行环境 | MTL0 (Apple M2) | Metal Shading |

### DYLD 路径配置

Python ctypes 调 dylib 前必须设置运行库路径，让 dylib 找到 GGML 依赖：

```python
GGML_BUILD = str(ENGINE_DIR / "ggml" / "build" / "src")
GGML_METAL = GGML_BUILD + "/ggml-metal"
GGML_BLAS  = GGML_BUILD + "/ggml-blas"
os.environ["DYLD_LIBRARY_PATH"] = f"{GGML_BUILD}:{GGML_METAL}:{GGML_BLAS}"
os.environ["QWEN3_TTS_USE_COREML"] = "0"  # M2 的 tensor API 被禁用
```

---

## 声纹提取（已完成 ✅）

### 参考音频

```
voice/Solavie.wav
  格式:    WAV PCM Int16
  采样率:   32000 Hz (代码自动重采样到 24000)
  时长:     38.6s
  声道:     Mono
```

### 提取过程

```bash
python scripts/extract_embed.py
# → Speaker Encoder 懒加载 (166ms)
# → ECAPA-TDNN → 1024 维 float32 向量
# → 缓存到磁盘 (4100 bytes, SHA256 校验)
```

### 缓存文件

```
embed_cache/
├── vier-embed-8973bac3f5fa4496.bin   ← 二进制 (1024×4=4096 字节 + 4 字节头)
└── vier-embed-8973bac3f5fa4496.txt   ← 可读预览 (前 16 个值)
```

缓存键 = SHA256(Solavie.wav 文件内容)[:16]

### 声纹向量采样（前 8 维）

```
[+0.0061, +0.0338, +0.0002, -0.0314, -0.0127, +0.0023, -0.1002, -0.0835, ...]
```

### 永久复用

```
首次:  声纹提取 166ms → 存盘
以后:  直接读缓存 → 灌入 Transformer → 合成语音
       ↑ 永远不再跑 Encoder
```

当 Solavie.wav 被替换时（SHA256 变化）→ 自动重新提取。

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

| # | 任务 | 状态 |
|:--|:-----|:--:|
| 1 | 编译 GGML + libqwen3tts.dylib | ✅ 完成 (752KB arm64) |
| 2 | 下载/转换 GGUF 模型 | ✅ 完成 (1.7GB + 325MB) |
| 3 | 录音 + 提取声纹 | ✅ 完成 (1024维, 166ms) |
| 4 | `tts_speak.py` 合成调试脚本 | ⬜ 待做 |
| 5 | `tts_daemon.py` HTTP 服务 | ⬜ 待做 |
| 6 | 流式 WebSocket + 块播放器 | ⬜ 待做 |
| 7 | Hook 集成（自动播报） | ⬜ 待做 |
| 8 | 3050 LAN 服务端 | ⬜ 待做 |

---

## Quick Reference

```bash
# 编译（一次）
cd /Users/clstmleng/Projects/vier-tts/engine
bash build.sh

# 声纹提取（一次 · 已完成）
cd /Users/clstmleng/Projects/vier-tts
python scripts/extract_embed.py
# → embed_cache/vier-embed-8973bac3f5fa4496.bin

# 查看声纹
cat embed_cache/vier-embed-8973bac3f5fa4496.txt

# 待实现：
# python scripts/tts_speak.py "Master~ 晚上好喵"
# python scripts/tts_daemon.py --daemon

# 健康检查
curl http://127.0.0.1:19974/v1/health

# 引擎指标
# dylib:    engine/build/qwen3tts.0.1.0.dylib (752KB arm64)
# 模型:     models/qwen3-tts-0.6b-f16.gguf (1.7GB)
# 声码器:   models/qwen3-tts-tokenizer-f16.gguf (325MB)
# 声纹:     embed_cache/vier-embed-*.bin (4.1KB · 1024 floats)
# 语音:     voice/Solavie.wav (38.6s · 32kHz · mono)

# 源码学习
# knowledge-base/learning/源码学习/qwen3-tts/
```
