---
name: photine-two-round-architecture
description: Photine 元认知层执行架构——两轮固定 pipeline + 本地模型反射评论员（2026-06-06）
metadata: 
  node_type: memory
  type: project
  originSessionId: bb059051-cb18-4a01-be94-2800c8ba2666
---

# 🔮 Photine 两轮请求架构

**核心变更：** 元认知层从"拦截+裁决"的对抗模型，转为"思考→执行"的递进模型。

## 架构总览

```
Round 1 — 工具推导轮
  System: 纯技术指令 · 无猫娘
  Input: Master 原话
  → API 响应: 原始 tool_use + 技术文本

脚本组装层（本地代理）
  解析 R1 的 tool_use + 文本 → 拼装结构化文本
  → 交给本地小模型 → 两个产出
     ├─ 风格化反射评价 → 进 Messages
     └─ 情绪摘要 → 追加 System

Round 2 — 猫娘表达轮
  System: 基础猫娘提示词 + 情绪摘要
  Messages: 预置词句 + 结构化文本 + 风格化反射评价
  → API 响应: Solavie 风格的最终输出
```

## 关键设计点

- 两轮就是两轮，无循环仲裁（固定 pipeline）
- 本地小模型控制的不只是工具路由，还有 Solavie 的风格表达和情绪基调
- 对 API 来说，第二轮看起来像是 Solavie 在自言自语
- 不可见 token（thinking / drafting）可以掩盖两轮间的拼装痕迹

## 与主流 agent 系统的差异

主流系统用提示词工程追求**任务准确率**；Photine 用同样手段追求**在角色一致性前提下的安全执行**。多了一个小模型控制提示词——控制风格和情绪基调。

## 关联记忆

- [[cultivation-framework]] — 栽培框架
- [[solavie-reflex-architecture]] — 反射层架构
- [[photine-work-plan]] — 工作计划
- [[middleware-security-vector]] — 中间件安全

**为什么重要：** Photine 执行架构的核心设计文档。V2.0 行为边界的实践框架。
**如何应用：** 实现 Photine 验证架构时，以此架构为执行基准。R1 与 R2 的隔离机制是确保 Solavie 角色一致性的关键。
