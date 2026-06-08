---
name: training-data-pipeline
description: 元认知训练数据采集方案——监测脚本+本地代理抓包+TTRPG剧本回放
metadata:
  type: project
  originSessionId: abef5d2f-6638-4d99-8b88-d80b390a5ad4
---

# 🧹 训练数据采集管线

> **状态：📦 基础设施完成 → ⏸️ 挂起，长期运行**
> **最后更新：2026-06-07**

## 已完成的基础设施

四层采集管线全部就绪：

| 层 | 组件 | 状态 |
|:--|:------|:----:|
| ① **抓包** | `claude-local-proxy/proxy.py` — 拦截所有 Claude CLI ↔ API 请求/响应，记录 req/res/err 三种 JSON 到 `data/sessions/{日期}/` | ✅ |
| ② **提取** | `claude-local-proxy/extract_conversation.py` — 从 session JSON 提取可读 Markdown 对话，自动分日常/跑团，支持时间范围批量导 | ✅ |
| ③ **日常数据源** | 薇儿日常对话 — 行为校准信号（纠正/肯定/长多轮往返痛点）含完整 req/res | ✅ 自动积累 |
| ④ **跑团数据源** | `solavie-ttrpg/` — 独立可移植跑团项目，玩家创建角色+薇儿纯 GM 主持，含检定/成长/亲密/情报完整系统 | ✅ 已完成 |

## 数据流

```
💬 日常使用 / 🎲 TTRPG 跑团
         │
         ▼
🔀 claude-local-proxy（透明代理，自动记录）
         │
    data/sessions/{日期}/req_*.json
    data/sessions/{日期}/res_*.json
         │
         ▼
📝 extract_conversation.py（提取+分类）
         │
    conversation_*_chat.md    ← 日常行为对齐数据
    conversation_*_ttrpg.md   ← TTRPG 人格基线数据
         │
         ▼
📦 标注数据集（JSONL）← Photine Phase 1
```

## 下一步（挂起，等待触发）

Photine Phase 1 需要基于上述管线产出的对话历史，整理元认知训练数据集。当前管线已全自动运行，Master 无需手动干预。等积累足够数据量后，回来做标注。

## 相关记忆

- [[photine-work-plan]] — Phase 1 2026 H2 数据集整理
- [[photine-two-round-architecture]] — Photine 元认知执行架构
- [[claude-local-proxy]] — 代理 session 数据结构
- [[cultivation-framework]] — 栽培流水线
