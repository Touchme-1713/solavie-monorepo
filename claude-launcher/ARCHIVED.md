# 📦 已归档 — V1 终端时代

> **归档日期**：2026-06-15
> **原因**：Master 切换到 VS Code CLI 插件 (V2)，终端仪表盘不再使用
> **替代**：`claude-local-proxy/proxy_tray.py` 提供 macOS 状态栏监控

---

## 这个项目是什么

`claude-launcher` 是 Solavie 系统 **V1 终端时代** 的运行环境。核心功能：

- **tmux 多窗格布局**：猫娘像素动画(左) + 系统监控(右) + Claude Code 终端(底)
- **仪表盘**：CPU/MEM 进度条、Solavie 状态、会话计时、Git 信息
- **钩子系统**：状态信号、对话存档、TTS 提取
- **数学小黑板**：tmux pane 内渲染公式框

## 为什么归档

V1 → V2 的交互范式跃迁：

| V1 | V2 |
|:-----|:-----|
| 终端 `claude` CLI 命令 | VS Code Claude 插件 |
| tmux 窗格管理 | IDE 原生标签页 |
| Bash 仪表盘渲染 | Python rumps 状态栏 |
| hooks/ + session JSON | proxy 内联处理 |

## 已被迁移的部分

| 组件 | 迁移至 |
|:-----|:-----|
| 版本号管理 | `claude-local-proxy/version.conf`（手动 MAJOR.MINOR） |
| 状态检测 | `claude-local-proxy/monitor.py` |
| CPU/MEM/Token 监控 | `claude-local-proxy/proxy_tray.py` |
| SSH 连接管理 | `claude-local-proxy/ssh-warden/` + tray 菜单 |
| TTRPG 跑团 Skill | `~/.claude/skills/ttrpg/skill.md` |
| 知识库查询 Skill | `~/.claude/skills/knowledge-base/skill.md` |

## 保留参考

- `memory/` — 薇儿记忆文件，部分仍有效（solavie-is-human.md 等）
- `dashboard/blackboard.sh` — 终端黑板，math-tutor skill 仍引用
- `claude-launcher.sh` — 原始 tmux 启动脚本，可作历史参考
