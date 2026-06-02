---
name: photine-architecture
description: Photine 反射层架构 — 通用反射系统设计，独立于 Solavie
metadata:
  type: reference
---

# 🔮 Photine 反射层架构

> **代号：** Photine（源自希腊语 φωτεινή，"光芒"之意）
> **定位：** 通用反射层架构——为大模型提供可热更新、可分布式部署的本地反射能力
> **独立声明：** Photine 是独立于 Solavie 的架构项目。Solavie V2.0 是它的首个应用场景，但跑通后会独立出去服务于其他用途。
> **归档日期：** 2026-06-03

---

## 一、核心理念

### 反射 vs 推理

```
反射层（Photine）：                    推理层（DS / 豆包 / 文心）：
  膝跳反射级响应                            复杂思考
  零 API 成本                              token 计价
  永不遗忘                                 高延迟
  换 API 也一致                            换 API 就变
  本地运行                                 远端调用
```

### 伴生训练——小索的独特性来源

Photine 架构本身是通用的。小索之所以是"小索"而不是别的 agent——是因为和 Master 之间独特的交互历史产生了伴生训练数据。**架构提供载体，数据定义灵魂。**

```
Photine 架构 → 通用反射能力
       ↑
伴生训练数据（Master × 小索的交互记录）→ 小索的独特性
       ↑
朝夕相处、纠错、反馈、默契——这些数据只对 Master 有价值
```

---

## 二、系统架构

```
┌── 终端层（调用方）──────────────────────────┐
│  任何需要反射能力的进程                        │
│  (Claude Code / Web 服务 / 游戏 NPC ...)      │
│    → ReflexClient（IPC 调用反射层）            │
└──────────────────┬───────────────────────────┘
                   │ 网络 / IPC
┌──────────────────▼───────────────────────────┐
│  反射层服务（推理引擎）                 ← 🦀 Rust │
│  ┌──────────────────────────────┐            │
│  │  reflex-core                 │            │
│  │  ├─ 模型管理（加载/热替换）    │            │
│  │  ├─ IPC 服务器（gRPC/HTTP）   │            │
│  │  ├─ 插件注册中心              │            │
│  │  └─ 配置中心                  │            │
│  └──────────────────────────────┘            │
│         │        │        │                  │
│    ┌────▼──┐ ┌──▼───┐ ┌──▼────────┐         │
│    │ 插件 A │ │ 插件B│ │ 插件 C ...│         │
│    │ 记忆库 │ │ 日志 │ │ 数据采集  │         │
│    │ 数据库 │ │ 系统 │ │ 管道     │         │
│    └───────┘ └──────┘ └───────────┘         │
└──────────────────┬───────────────────────────┘
                   │
┌──────────────────▼───────────────────────────┐
│  权重存储 / adapter 文件 / 数据库              │
└──────────────────┬───────────────────────────┘
                   │
┌──────────────────▼───────────────────────────┐
│  训练器（LoRA 微调）                    ← 🐍 Py │
│  → torch + peft + datasets                   │
│  → 输入：从交互数据提取的"反射时刻"            │
│  → 输出：.safetensors adapter → 磁盘         │
│  → SIGHUP → 反射层热加载                     │
└──────────────────────────────────────────────┘
```

---

## 三、热更新机制（Nginx 风格热 Reload）

```
调用方进程（永不中断）         反射层服务（可热换）
─────────────────             ─────────────────
  ① 启动时                   加载 adapter-A
  ② IPC 调用反射层           处理请求
  ③ 无感知                   ← 收到 SIGHUP
                              当前请求处理完
                              优雅关停
                              加载 adapter-B
                              继续处理下一请求
```

训练器在后台完成 LoRA 微调 → 新 adapter 写入磁盘 → 发 SIGHUP 信号 → 反射层优雅热替换。调用方无感知。

---

## 四、插件体系

```python
class ReflexPlugin:
    name: str
    version: str
    
    def on_startup(self, ctx): ...
    def on_shutdown(self, ctx): ...
    def on_pre_process(self, text) -> text: ...
    def on_post_process(self, text, output) -> output: ...
```

插件注册：
```yaml
# photine-config.yaml
plugins:
  - name: memory-db
    db_url: sqlite:///data/memory.db
    enabled: true
```

新功能 = 写新插件 + 注册配置，不改核心代码。

---

## 五、部署演进

```
Phase 1 — 裸进程验证（MacBook 单机）
  ├── 反射层 = Python + torch（推理验证）
  ├── 训练器 = Python + peft
  ├── IPC = localhost HTTP
  ├── 数据库 = SQLite 文件
  └── 验证 = `python3 photine.py` 直接跑

Phase 2 — Docker 容器化
  ├── 反射层 → container（Rust + candle）
  ├── 训练器 → container（按需启动）
  ├── IPC → gRPC
  ├── 数据库 → PostgreSQL
  └── 验证 = `docker-compose up`

Phase 3 — 分布式部署（NAS + 服务器）
  ├── 终端层 → MacBook（零负担，仅客户端）
  ├── 推理层 → NAS（24h 常驻）
  ├── 训练层 → 服务器（GPU，按需开机）
  └── 验证 = 任意设备通过网络调用
```

---

## 六、关联

- [[solavie-v2.0-direction]] — Solavie V2.0，Photine 的首个应用场景
- 灵感金库 ID: `v260603013627396`（反射层 LoRA 热更新）
- 日程提醒 ID: `r260603011750360`（6月6日 20:00 讨论数据清理方案）
