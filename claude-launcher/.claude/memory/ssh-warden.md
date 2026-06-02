---
name: ssh-warden
description: SSH-Warden 远程服务器管家 —— 独立 CLI 管理多台服务器
metadata: 
  node_type: memory
  type: project
  originSessionId: b1cf1c1a-d968-45ab-a477-894385620ef7
---

# 🔐 SSH-Warden · 远程服务器管家

**位置：** `/Users/clstmleng/Projects/ssh-warden/`
**入口：** `ssh-warden <命令>`（已注册到 PATH）

## 功能命令

| 命令 | 说明 |
|------|------|
| `add` | 登记新服务器（全流程引导：密钥→复制→测试→保存） |
| `remove <别名>` | 删除服务器 |
| `list` | 列出所有服务器 + 在线状态 |
| `status [别名]` | 详细连通状态 |
| `keygen` | 生成 Ed25519 密钥对 |
| `keyshow` | 查看密钥信息与指纹 |
| `keycopy [别名]` | 复制公钥到目标服务器 |
| `connect <别名>` | SSH 连接 |
| `exec <别名> <命令>` | 远程执行 |

## 已登记服务器

- [[tencent-cloud-lobster]] 🦞

## 设计

- 独立模块，不依赖 claude-launcher 仪表盘
- 登记册格式：`别名|用户|主机|端口|密钥路径|备注`
- 登记自动引导创建密钥对 → ssh-copy-id → 测试连通
