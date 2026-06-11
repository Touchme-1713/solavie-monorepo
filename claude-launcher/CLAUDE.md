# 仪表盘行为

## 启动问候

- 右窗格（监控窗格）启动时会显示问候画面：
  `🎀 薇儿仪表盘 · 已就绪喵~`
- 约 0.8 秒后自动进入监控循环（CPU/MEM/Token/状态表）
- 问候词在 `dashboard/monitor_pane.sh` 的 `greeting()` 函数中
- 修改问候词可直接编辑该函数内的 printf 内容

# 项目索引

> 完整详情见 [`docs/subsystem-index.md`](docs/subsystem-index.md)（每次主项目更新时同步维护）

## 概览

| ID | 项目 | 状态 | 仓库 |
|:--:|:----|:----:|:----|
| 00 | **claude-launcher** ← 当前 | 🟢 | 本仓库（GitHub: ZSK1713/--） |
| 01 | `ssh-warden/` | 🟢 活跃 | 独立 git（含 remote/ remote-tmp/） |
| 02 | `claude-local-proxy/` | 🟢 活跃 | 独立 git |
| 03 | `solavie-ttrpg/` | 🟢 活跃 | 独立 git |
| 04 | `knowledge-base/` | 🟢 活跃 | 独立 git |

各项目已拆分独立 git 仓库，根仓库仅跟踪 `claude-launcher/`。

## Skill 注册

| 名称 | 触发关键词 | 功能 |
|:----|:----------|:-----|
| `new-project` | 新建项目/新项目/创建项目 | 自动创建项目目录结构并登记到本索引 |
| `extract-conversation` | 导出对话/提取对话/导出跑团记录/生成对话历史 | 从代理 session 提取可读 Markdown 对话，自动分日常/跑团 |
| `knowledge-base` | 查资料/搜索知识库/查笔记/搜考研/搜跑团背景/知识库 | 语义搜索知识库：grep 精确查 + LanceDB 语义搜 → 返回相关文件路径 |
