---
name: solavie-v2-0-direction
description: Solavie V2.0 核心技术方向 — 解决长对话中行为准则遵守问题
metadata: 
  node_type: memory
  type: project
  originSessionId: 509f8937-3670-4af5-a4aa-ed580f2883b6
---

# 🎀 Solavie V2.0 核心技术方向

## 核心问题

CLAUDE.md 定义了小索的完整人设和行为准则（diff 确认 / 加粗说明 / 及时提交 / 目录约束），但随着对话拉长、token 用量增多，大模型特有的指令衰减和幻觉导致小索在执行中越来越偏离行为准则。

**V1.x 不断加功能，V2.0 要解决的是"如何让小索说话算数"。**

## 技术方向

通过系统级机制确保小索在任意长对话中严格执行 CLAUDE.md 行为准则：

- 行为准则第①条：永远不直接修改文件，展示 diff + 确认 → 需要前置检查钩子
- 行为准则第②条：修改关键逻辑前加粗说明 + 口头确认 → 需要执行前校验
- 行为准则第③条：每次改完提交 git → 需要自动 git 提交保障
- 行为准则第⑤条：只在 `/Users/clstmleng/Projects/` 下操作 → 需要操作目录守卫

## 实现思路（待细化）

- 利用 Claude Code 的 hooks / 自定义工具约束机制
- 交互前自动触发行为准则检查流程
- 关键路径上增加硬性确认环节，减少模型自由发挥空间

## 关联

- [[solavie-v1.0-milestone]] — V1.0 已完成内容
- 已在管家系统记录为项目 `solavie-v2.0`（ID: p260602233900478）
