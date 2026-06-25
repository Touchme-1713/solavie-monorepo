---
name: request-flow-anatomy
description: 完整请求流解剖 — 从 Master 按下发送键到薇儿输出的 7 步链路，标注每步的拦截机会
metadata:
  type: reference
---

# 🔍 请求流完整解剖

> **分析时间**: 2026-06-15
> **涉及组件**: Claude Code CLI → claude-local-proxy → DeepSeek API
> **关键洞察**: proxy 层是最理想的 harness 拦截位置

## 七步链路

```
① 启动时（一次性）
   Claude Code 读取 CLAUDE.md → 读取 MEMORY.md → Harness 召回相关记忆
   → 组装 System Prompt（身份 + 猫娘人格 + 记忆 + 环境 + Skills）

② Master 按下发送键
   Claude Code 检查 Skill 触发器 → "聊聊天"不匹配任何关键词
   ⚠️ 痛点：知识库里有相关记忆，但没人主动去搜
   → 组装完整请求体（system + messages + tools + thinking）

③ Proxy 层拦截 (claude-local-proxy :8080)
   ProxyHandler.handle() 读取 body → 过滤 headers → 注入真实 API key
   → 保存 req_*.json → 转发到上游
   ⚠️ 当前纯透传，不动 body（不改 system、不改 messages）

④ 上游 API 处理
   DeepSeek API 推理 → 返回 SSE 流
   (message_start → thinking/text blocks → message_delta → message_stop)

⑤ Proxy 接收响应 + 记录
   读取 resp_body → 提取 token 用量 → 保存 res_*.json
   → 记录 token_log → 返回原始响应给 Claude CLI

⑥ Claude Code 解析 + 渲染
   解析 thinking（不展示）→ 解析 text（逐字渲染）→ 解析 tool_use（执行工具）
   → message_stop 本轮结束

⑦ 下一轮对话
   messages 数组追加了本轮的 assistant + tool_use/tool_result
   ⚠️ memory/*.md 不会自动更新，新 session 时记忆消失
```

## 拦截机会分析

| 节点 | 现状 | 可做的事 |
|:---|:---|:---|
| ②→③ 之间 | Claude Code 只注入启动时召回的 memory | 动态感知——分析最新消息，搜索知识库 |
| ③→④ 之间 | proxy 纯透传，不动 body | **注入层**——在 system prompt 末尾追加匹配到的记忆 |
| ⑤→⑥ 之间 | 响应原样返回 | 响应后分析——判断是否值得记住 |
| ⑥→⑦ 之间 | 对话历史只在 messages 里 | **反馈层**——自动写 memory |

## 最佳拦截位：③ Proxy.handle()

选择 proxy 层的原因：
1. 对 Claude Code **完全透明**，不需要改 CLI
2. 请求体已完整拿到（system + messages + tools）
3. 可以改 body 再转发，不影响下游
4. 响应回来后可以分析，再决定是否写记忆

## 当前痛点

- 记忆、知识库、会话记录都基础设施完备
- 但每层都是**孤岛**，靠 Master 手动调度
- Skill 是"被动等待关键词"模式，不会主动介入
- 缺一根**主动编排的脊椎**

## 相关记忆

- [[claude-local-proxy]] — proxy 架构与数据格式
- [[photine-two-round-architecture]] — 两轮 API 调用设计
- [[solavie-system-architecture]] — 系统整体架构
- [[harness-pipeline-proposal]] — 基于本文分析提出的 pipeline 方案
- [[ai-assisted-engineering-methodology]] — 六步工程法
