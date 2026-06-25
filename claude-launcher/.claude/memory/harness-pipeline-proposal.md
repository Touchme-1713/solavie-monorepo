---
name: harness-pipeline-proposal
description: Harness 编排层方案 — 在 claude-local-proxy 中构建感知→注入→反馈三层 pipeline，解决记忆/知识被动触发问题
metadata:
  type: project
---

# 🔧 Harness 编排层方案

> **提出时间**: 2026-06-15
> **状态**: 📝 设计阶段，待 Master 决策
> **插入点**: claude-local-proxy 的 ProxyHandler.handle()

## 问题

基础设施完备（记忆系统、向量知识库、会话记录），但每层都是孤岛，靠 Master 手动调度。
Skill 是被动等待关键词的模式，不会主动感知对话主题并注入相关记忆。

## 三层架构

```
Claude CLI → ┌─────────────────────────────────┐ → DeepSeek API
             │         claude-local-proxy        │
             │  ┌────────┬────────┬──────────┐  │
             │  │ 感知层  │ 注入层  │ 反馈层   │  │
             │  │ 意图   │ System │ 记忆归档  │  │
             │  │ 知识库  │ Prompt │ 候选队列  │  │
             │  │ 搜索   │ 组装   │          │  │
             │  └────────┴────────┴──────────┘  │
             └─────────────────────────────────┘
```

### ① 感知层 (perceiver.py)

- 从 messages 中提取最后 N 条用户消息
- 轻量关键词提取（正则 + jieba）
- 异步调用 LanceDB 语义搜索（超时 500ms 熔断）
- 相关性打分，返回 Top-3 记忆
- 消息与上一轮相同时使用缓存

### ② 注入层 (injector.py)

- 将匹配记忆以 `<system-reminder>` 标签注入 system prompt 末尾
- 只用摘要形式，硬限制 500 tokens
- 相关性 < 阈值时不注入（宁缺毋滥）
- 不改动 messages 和 tools

### ③ 反馈层 (reflector.py)

- 分析本轮对话，判断是否有"值得记住"的信息
- 收集到候选队列（不在请求链路中写磁盘）
- idle 时批量处理：去重 → 小模型判断 → 写入 memory/*.md
- 记忆分层：user / feedback / project / insight

## Pipeline 调度器 (pipeline.py)

改造 ProxyHandler.handle() 为可插拔管道：
```python
async def handle(self, request):
    body = parse(request)
    perception = await perceiver.perceive(body.messages)  # 感知
    body.system = injector.inject(body.system, perception)  # 注入
    response = await forward(body)                          # 转发
    asyncio.create_task(reflector.reflect(body, response))  # 反馈 (fire-and-forget)
    return response
```

## 文件结构

```
claude-local-proxy/
├── proxy.py                    # [重构] 提取 _forward()，预留 pipeline 插槽
├── config.yaml                 # [扩展] harness 配置段
├── harness/
│   ├── pipeline.py             # Pipeline 调度器
│   ├── perceiver.py            # 感知层
│   ├── injector.py             # 注入层
│   ├── reflector.py            # 反馈层
│   └── kb_client.py            # 知识库搜索客户端
```

## 配置

```yaml
harness:
  enabled: false              # 总开关，默认关闭
  perceiver:
    timeout_ms: 500
    relevance_threshold: 0.7
    max_memories: 3
  injector:
    max_tokens: 500
  reflector:
    memory_dir: "~/.claude/projects/.../memory/"
    process_on_idle: true
```

## 分阶段实施

| 阶段 | 内容 | 改动量 | 风险 |
|:---:|:---|:---:|:---:|
| Phase 0 | proxy.py 重构——提取 _forward()，预留插槽 | ~30 行 | 低 |
| Phase 1 | pipeline.py + config ——空管道框架 + 热开关 | ~80 行 | 低 |
| Phase 2 | kb_client.py ——封装 search.py，超时熔断 | ~60 行 | 中 |
| Phase 3 | perceiver.py ——意图分类 + 搜索编排 | ~120 行 | 中 |
| Phase 4 | injector.py ——System Prompt 注入 | ~50 行 | 低 |
| Phase 5 | reflector.py ——反馈层 + idle 批量写 | ~150 行 | 高 |
| Phase 6 | 观测调参 ——实际对话中调整阈值和策略 | — | — |

## 关键风险与应对

| 风险 | 应对 |
|:---|:---|
| 延迟增加 | Phase 0-4 不改动转发路径，搜索异步并行，超时 500ms |
| Token 爆炸 | 记忆块硬限制 500 tokens，Top-3 摘要形式 |
| 错误记忆污染 | 先写候选队列，idle 时去重 + 判断再落盘 |
| 配置错误 | `enabled: false` 默认关闭，控制接口动态切换 |

## 与 Photine 两轮架构的关系

- Photine：两轮 API 调用分离技术与猫娘（解决人格一致性问题）
- 本方案：在透传的同时注入记忆上下文（解决被动触发问题）
- 两者互补，可以叠加

## 相关记忆

- [[request-flow-anatomy]] — 请求流分析，本方案的问题来源
- [[claude-local-proxy]] — 拦截层的技术基础
- [[photine-two-round-architecture]] — 互补的两轮架构设计
- [[solavie-system-architecture]] — 系统整体架构
- [[solavie-reflex-architecture]] — 反射层设计
- [[photine-work-plan]] — Photine 工作计划
