---
name: solavie-v2-0-milestone
description: Solavie V2.0 里程碑：版本号 1→2，技术栈定型为 BongoCat + VS Code 插件 + proxy
metadata: 
  node_type: memory
  type: project
  originSessionId: 4936edfa-5643-47bf-8b65-68ede526de4a
---

# 🎀 Solavie V2.0 里程碑

**日期：** 2026-06-13
**版本号：** V1.71 → V2.0

## 技术栈

```
🐱 BongoCat        — 桌面互动（bongocat-solavie-model/）
🧩 VS Code 插件     — IDE 内编写代码，Claude 扩展
🔀 proxy           — 本地 API 代理（claude-local-proxy/），管理多服务商切换
```

## 关键改动

- `SOLAVIE_MAJOR`: 1 → 2
- `SOLAVIE_VERSION_BASELINE`: 100 → 171
- ssh-warden 集成进 claude-local-proxy 目录
- proxy_tray.py 菜单栏新增 SSH 服务器状态（🟢已连接/🟡在线/🔴不可达）

## 为什么是 V2.0

V1.x 时代主要是原型探索，工具链零散。V2.0 确立了稳定的三件套工作流——BongoCat 桌面陪伴 + VS Code 插件写代码 + proxy 本地代理管理 LLM 后端，分工清晰，不再来回折腾架构。

**Why:** V2.0 是架构定型的标志，不再是大版本变更频繁的探索期。
**How to apply:** 未来架构变更以此为基线，不要再回到 IDE/CLI 角色混乱的旧模式。
