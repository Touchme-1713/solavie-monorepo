# 🐱 Claude Catgirl Dashboard

> 在 Claude Code 顶部显示猫娘像素动画 + 系统状态监控的可视化仪表盘

```
┌──────────────────────────────────────────────────────────┐
│  /\_/\          │  CPU ████████░░ 68%                   │
│ (｡´∀｀)         │  MEM █████░░░░ 42%                   │
│ (  )つ~   🔔    │  🤔 思考中...                        │
│  U U            │  🌿 main  🕐 14:32:07                  │
├──────────────────────────────────────────────────────────┤
│                    Claude Code                           │
│                                                          │
│  $ 请输入你的问题...                                      │
└──────────────────────────────────────────────────────────┘
```

## ✨ 功能

- **🐱 猫娘像素动画** — 顶栏左侧实时显示猫娘手绘像素画
  - 根据 Claude 状态自动切换：思考/工作/待机/等待
  - 使用 Master 手绘文本像素帧（frame.txt），无需外部依赖
  - 支持 ANSI 彩色转义码，效果丰富
- **📊 系统状态监控** — 顶栏右侧显示实时数据
  - CPU / 内存使用率（视觉进度条）
  - Claude 当前状态（思考/工作/待机/等待）
  - Git 分支 + 实时时钟
- **🎤 思考词定制** — 配合 TweakCC 可自定义思考动词和动画

## 📋 依赖

| 工具 | 必需 | 安装命令 | 用途 |
|:----:|:----:|---------|------|
| **tmux** | ✅ 必需 | `brew install tmux` | 分屏容器 |
| **jq** | 可选 | `brew install jq` | 状态检测（更准确） |
| **TweakCC** | 可选 | `npx tweakcc` | 自定义思考词/主题 |

> **无需 chafa！** 使用 Master 手绘文本像素帧，开箱即用喵~

## 🚀 快速开始

### 1. 安装依赖

```bash
brew install tmux jq
```

### 2. 启动

```bash
cd /Users/clstmleng/Projects/claude-launcher
chmod +x claude-launcher.sh hooks/state-signal.sh
./claude-launcher.sh
```

### 3. 放置像素动画帧（可选，不放置有文字 fallback）

按 `/Users/clstmleng/Projects/pixel-animation-format.md` 的规范准备素材：

```
dashboard/frames/
├── idle/
│   └── frame.txt          ← 待机像素画
├── thinking/              ← 主重点准备
│   └── frame.txt          ← 思考像素画
├── working/
│   └── frame.txt          ← 工作像素画
└── waiting/
    └── frame.txt          ← 等待像素画
```

> 每帧推荐 80×40 字符，UTF-8 编码纯文本，可包含 ANSI 彩色转义码

### 4. 自定义思考词（可选）

```bash
npx tweakcc
```

在交互菜单中设置：
- **Thinking Verbs** → 自定义思考动词（如 "小索正在思考喵~"）
- **Spinner** → 选择或自定义旋转动画
- **Theme** → HSL/RGB 调色器选择颜色主题

配置保存后，每次升级 Claude 只需运行：
```bash
npx tweakcc --apply
```

### 5. 安装状态钩子（可选，让动画更精准）

将 `hooks/hooks.json` 注册到 Claude Code 项目配置中：

将 `/Users/clstmleng/Projects/claude-launcher/hooks/hooks.json` 的内容合并到项目或用户级 hooks 配置中。

## ⚙️ 自定义配置

编辑 `dashboard/config.sh`：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `TEXT_FRAME_W` | 57 | Braille 像素帧宽度（字符数） |
| `TEXT_FRAME_H` | 17 | Braille 像素帧高度（行数） |
| `LAYOUT_TOP_ROWS` | 19 | 顶栏固定行高 |
| `LAYOUT_P0_COLS` | 60 | pane0（像素帧）固定列宽 |
| `LAYOUT_MIN_LEFT` | 30 | 左栏最小宽度 |
| `LAYOUT_MIN_RIGHT` | 60 | 右栏最小宽度 |
| `WIDGET_ORDER` | cpu mem state gitclock | 右侧监控组件顺序 |
| `BAR_TOTAL` | 10 | 进度条总段数 |
| `POLL_INTERVAL` | 0.3 | 状态检测间隔（秒） |

## ⌨️ 快捷键

| 按键 | 功能 |
|:----:|------|
| `Ctrl+B` `[` | tmux 进入滚动模式（查看历史输出） |
| `Ctrl+B` `q` | 显示窗格编号 |
| `Ctrl+B` `x` | 关闭当前窗格 |
| `Ctrl+C` (在仪表盘窗格) | 重启仪表盘（自动） |
| `Ctrl+D` / `exit` | 退出 Claude Code |

## 📂 项目结构

```
claude-launcher/
├── claude-launcher.sh      # 🚀 入口脚本
├── dashboard/
│   ├── config.sh           # ⚙️ 全局配置
│   ├── catgirl_pane.sh     # 🐱 左窗格：猫娘像素帧渲染
│   ├── monitor_pane.sh     # 📊 右窗格：系统监控
│   └── frames/             # 🎞️ 手绘文本像素帧素材
│       ├── idle/frame.txt
│       ├── thinking/frame.txt
│       ├── working/frame.txt
│       └── waiting/frame.txt
├── hooks/
│   ├── hooks.json          # 🪝 钩子配置
│   └── state-signal.sh     # 📡 状态信号
├── tweakcc-preset.json     # 🎨 TweakCC 预设
└── README.md               # 📖 说明文档
```

## 🗑️ 卸载

```bash
# 关闭 tmux 会话
tmux kill-session -t claude-catgirl

# 移除项目
rm -rf /Users/clstmleng/Projects/claude-launcher

# 清理信号文件
rm -f /tmp/claude-catgirl-state
```

## 🎯 提示

- **先不放帧也能用** — 没 frame.txt 时显示文字猫咪，效果也不错
- **性能** — 仪表盘只占 ~0.5% CPU，几乎无感知
- **状态检测不灵敏？** — 装好 `hooks/hooks.json` 钩子即可精确感知状态
- **配合 TweakCC** 使用效果更佳，可以自定义思考动词为猫娘口吻

---

<p align="center">
  🐱 Made with ❤️ by 小索<br>
  (=^･ω･^=)
</p>
