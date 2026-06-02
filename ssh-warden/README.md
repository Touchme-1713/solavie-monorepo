# 🔐 SSH-Warden · 远程服务器管家

独立、轻量的 SSH 远程服务器管理 CLI 工具喵~ 🐱

一次登记，永远免密码畅连。支持多台服务器，密钥管理一条龙。

---

## 📦 安装

```bash
# 1. 进入项目目录
cd ~/Projects/ssh-warden

# 2. 给主脚本加执行权限
chmod +x warden.sh

# 3. （可选）加入 PATH 方便全局使用
ln -s "$PWD/warden.sh" /usr/local/bin/ssh-warden
```

## 🚀 快速上手

```bash
# 登记第一台服务器（全流程引导 → 密钥 → 复制 → 测试）
ssh-warden add

# 连接服务器
ssh-warden connect 腾讯云龙虾

# 列出所有服务器
ssh-warden list

# 检查状态
ssh-warden status
ssh-warden status 腾讯云龙虾
```

## 📋 命令参考

### 服务器管理

| 命令 | 说明 |
|------|------|
| `add` | ➕ 登记新服务器（交互式全流程引导） |
| `remove <别名>` | ❌ 删除服务器 |
| `list` | 📋 列出所有已登记服务器 |
| `status [别名]` | 📊 检查服务器连通状态 |

### 密钥管理

| 命令 | 说明 |
|------|------|
| `keygen` | 🔑 生成 Ed25519 密钥对 |
| `keyshow` | 🔍 查看现有密钥信息与指纹 |
| `keycopy [别名]` | 📤 复制公钥到目标服务器 |

### 远程操作

| 命令 | 说明 |
|------|------|
| `connect <别名>` | 🔗 SSH 连接到指定服务器 |
| `exec <别名> <命令>` | 🖥️ 在远程服务器执行命令 |

## 🗂️ 目录结构

```
ssh-warden/
├── warden.sh           # 主入口 CLI
├── warden-config.sh    # 服务器登记册（可手动编辑）
├── lib/
│   ├── utils.sh        # 颜色/输出/交互/配置读写
│   ├── key.sh          # 密钥生成/查看/复制
│   ├── core.sh         # 登记/删除/列表
│   └── connect.sh      # 状态/连接/远程执行
└── README.md
```

## 🎯 设计原则

- **独立模块** — 不依赖 `claude-launcher` 仪表盘，可单独使用
- **扩展友好** — 登记册格式 `"别名|用户|主机|端口|密钥路径|备注"`，新增服务器只需加一行
- **全流程引导** — 登记时自动检查密钥 → 帮助生成 → 复制到服务器 → 测试连通
- **非侵入式** — 不修改用户 `~/.ssh/config`，自己的钥匙自己管
