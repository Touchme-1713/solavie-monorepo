# 🗂️ 子系统索引

> 主项目 claude-launcher 的子系统状态一览。每次主项目更新时同步更新本索引。

---

## 索引总表

| ID | 项目 | 状态 | 版本 | 最后更新 | 说明 |
|:--:|:----|:----:|:----:|:--------:|:------|
| 00 | **claude-launcher** | 🟢 活跃 | `v3.x` | 2026-06-07 | 主项目：猫娘仪表盘 + Skill 定义 + 管家集成 |
| 01 | **solavie-butler** | 🟢 活跃 | `v1.0.0` | 2026-06-07 | 薇儿管家系统（待办/日志/项目登记） |
| 02 | **ssh-warden** | 🟢 活跃 | `v1.2.0` | 2026-06-07 | SSH 远程服务器管家 + 远程设备管理（含 remote/ remote-tmp/） |
| 03 | **claude-local-proxy** | 🟡 进行中 | `v0.1.0` | 2026-06-07 | 本地 API 代理拦截脚本 |
| 04 | **story** | 🟢 活跃 | `v2.x` | 2026-06-07 | 花冠与火铳 小说 + TTRPG 跑团 |
| 05 | **solavie-pixel-manager** | 🟡 新建 | `v0.1.0` | 2026-06-07 | 像素画管理：一键替换/回滚/归档 |
| 06 | **solavie-ttrpg** | 🟢 活跃 | `v1.x` | 2026-06-07 | 花冠与火铳 TTRPG 引擎脚本 |
| 07 | **knowledge-base** | 🟢 活跃 | `v0.1.0` | 2026-06-08 | 本地知识库：Markdown + Obsidian + LanceDB 语义索引 |

---

## 各项目详情

### 00 · claude-launcher

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/claude-launcher/` |
| 仓库 | `ZSK1713/--` (GitHub) |
| 版本 | `v3.x` |
| 状态 | 🟢 活跃 |
| 核心功能 | 猫娘像素动画仪表盘 + Skill 系统 + 管家集成 |
| 关键文件 | `CLAUDE.md`, `dashboard/`, `.claude/skills/`, `docs/` |

### 01 · solavie-butler

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/solavie-butler/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v1.0.0` |
| 状态 | 🟢 活跃 |
| 核心功能 | 待办管理、日志记录、项目登记、定时检查 |
| 关键文件 | `data/projects.json`, `data/reminders.json`, `data/journal.json` |
| 备注 | 数据文件由 Claude Code 会话直接读写 |

### 02 · ssh-warden

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/ssh-warden/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v1.2.0` |
| 状态 | 🟢 活跃 |
| 核心功能 | SSH 服务器登记、密钥管理、连接执行 + 远程设备管理（NAS 挂载/远程终端） |
| 关键文件 | `warden.sh`, `warden-config.sh`, `lib/`, `remote-mount.sh`, `remote-config.sh` |
| 内嵌模块 | `remote/`（同步目录）、`remote-tmp/`（临时目录）作为 git submodule |

### 03 · claude-local-proxy

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/claude-local-proxy/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v0.1.0` |
| 状态 | 🟡 进行中 |
| 核心功能 | 拦截 Claude CLI ↔ API 通信、保存数据、测试注入、多服务商管理、Token 用量记录 |
| 关键文件 | `proxy.py`, `proxy.sh`, `config.yaml` |
| 搭建指南 | `docs/local-claude-proxy-guide.md`（在 claude-launcher/docs/） |

### 04 · story

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/story/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v2.x` |
| 状态 | 🟢 活跃 |
| 核心功能 | 花冠与火铳 小说正文 + TTRPG 跑团系统 |
| 关键文件 | `setting.md`, `破甲弹.md`, `chapters/`, `ttrpg/` |

### 05 · solavie-pixel-manager

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/solavie-pixel-manager/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v0.1.0` |
| 状态 | 🟡 新建 |
| 核心功能 | 像素画帧管理：一键替换仪表盘像素画 + 更新记录回滚 + 成果分类保存 |
| 关键文件 | `manager.sh`, `archive/` |

### 06 · solavie-ttrpg

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/solavie-ttrpg/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v1.x` |
| 状态 | 🟢 活跃 |
| 核心功能 | 花冠与火铳 TTRPG 引擎脚本（检定/任务/成长/亲密/存档） |
| 关键文件 | `ttrpg.py` |

### 07 · knowledge-base

| 字段 | 内容 |
|:----|:------|
| 路径 | `Projects/knowledge-base/` |
| 仓库 | 独立 git（无远程） |
| 版本 | `v0.1.0` |
| 状态 | 🟢 活跃 |
| 核心功能 | 本地知识库：考研资料 + 跑团背景 + 个人笔记。Markdown + Obsidian 双向链接 + BGE-small-zh + LanceDB 语义索引 |
| 关键文件 | `scripts/convert.py`, `scripts/build_index.py`, `scripts/search.py` |
| 依赖 | `sentence-transformers`, `lancedb`, `pymupdf`, `ebooklib`, `beautifulsoup4` |
| 备注 | 向量库只存摘要不切片正文，查询返回文件路径后 Read 完整内容 |

---

## 更新记录

| 日期 | 更新内容 |
|:----:|:---------|
| 2026-06-07 | 🏗️ 首次建立本索引（拆分独立仓库完成） |
| 2026-06-07 | 🌐 remote-mount.sh 从 dashboard 迁入 ssh-warden + 去除 Tailscale |
| 2026-06-07 | 🎀 新增 solavie-pixel-manager 项目 + 像素相关文档归位 claude-launcher/docs/ |
| 2026-06-07 | 📂 remote/ remote-tmp/ 移入 ssh-warden（v1.2.0）统一管理 |
| 2026-06-08 | 📚 新增 07-knowledge-base：本地知识库（Markdown + Obsidian + LanceDB 语义索引） |
| 2026-06-08 | 🎲 补充 06-solavie-ttrpg（此前遗漏） |

---

<p align="center">
  🗂️ 维护者：薇儿 · (=^･ω･^=)
</p>
