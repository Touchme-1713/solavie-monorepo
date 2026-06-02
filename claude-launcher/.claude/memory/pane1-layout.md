---
name: pane1-layout
description: pane1（Mac状态监控窗格）的行列布局与widget对照表
metadata: 
  node_type: memory
  type: reference
  originSessionId: 338cd303-e0cf-423b-88b2-4c95b55498c6
---

# 📊 pane1 布局（monitor_pane.sh）

## 当前布局（2026-06-01 最终版）

```
行1: 💻 CPU ░░░░░░░░░░ 8%   💾 MEM ████░░░░░░ 40%  📡 ↓4KB  ↑10KB
行2: 🤖 deepseek-v4      📊 607,620 tok          ⏱ 129m
行3: 🎀 Solavie V1.74    🏷️ Claude V2.1.158
```

## 行×列 对照表

| 位置 | 图标 | 内容 | 数据来源 | 格式 |
|------|------|------|----------|------|
| 行1列1 | 💻 | CPU 百分比 | `get_cpu_usage()` + `make_bar` | `"💻 CPU $cpu_bar $cpu%"` |
| 行1列2 | 💾 | MEM 百分比 | `get_mem_usage()` + `make_bar` | `"💾 MEM $mem_bar $mem%"` |
| 行1列3 | 📡 | 上下行网速 | `get_net_speed()` → `format_speed` | `"📡 ↓$in_fmt  ↑$out_fmt"` |
| 行2列1 | 🤖 | 模型名称 | `get_model_info()` | `"🤖 $model_info"` |
| 行2列2 | 📊 | Token 统计 | `get_total_output_tokens()` → `format_number` | `"📊 $(format_number "$total_output") tok"` |
| 行2列3 | ⏱ | 会话时长 | `get_elapsed_time()` | `"⏱ $elapsed"` |
| 行3列1 | 🎀 | Solavie 版本 | `get_solavie_version()` | `"🎀 Solavie $solavie_ver"` |
| 行3列2 | 🏷️ | Claude 版本 | `get_claude_version()` | `"🏷️ Claude V${claude_ver%% (*}"` |

## 技术参数

- **对齐方式**: `pad_visual` 按视觉宽度填充（区分 emoji 双宽、变体选择符零宽）
- **列宽**: SLOT=25（每格统一宽度）
- **列间距**: 1 空格（emoji 之间距离 = 26 列）
- **进度条**: `make_bar(total=10)` 10 个字符
- **清屏**: `\033[2J\033[H`（单 printf 输出 3 行）
- **文件位置**: `dashboard/monitor_pane.sh` → `render_mac_status()` 函数
- **渲染**: `printf '\033[2J\033[H  %b%s %b%s %b%s\n  %b%s %b%s %b%s\n  %b%s %b%s'` 格式串

## 关键函数

- `pad_visual str target`: 按视觉宽度填充到 target 列
- `make_bar val`: 生成 10 字符进度条（█填充 ░空白）
- `justify left right target`: 两端对齐填充（已废弃不用）

## pane2（zsh 交互终端）

- **文件**: `dashboard/pane1b.sh`
- **功能**: 直接就是 zsh shell，Master 可以在这里敲任何命令
- **启动**: `exec zsh`（通过 pane1b.sh 启动）
- **尺寸**: 121×15
- **用途**: 不用开新终端就能在仪表盘里跑命令行喵～