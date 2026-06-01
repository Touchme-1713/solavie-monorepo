#!/bin/bash
# ============================================================================
# 🌐 远程设备配置 —— IP + MAC 地址双重验证
# 在这里添加你的远程开发设备。
# 连接时会验证 IP + MAC 地址是否匹配，防止局域网仿冒喵～
# ============================================================================

# ── 本地挂载根目录 ──────────────────────────────────────────────────────────
# SSHFS 挂载点会创建在该目录下的 <设备名>/ 子目录
REMOTE_MOUNT_BASE="$HOME/Projects/remote"

# ── 远程设备列表 ────────────────────────────────────────────────────────────
# 格式（管道 | 分隔，7 个字段必须完整）：
#   "设备名|SSH用户|IP地址|SSH端口|路径Shell|MAC地址|用途"
#
# 字段说明：
#   1. 设备名      — 命令别名（mount/umount/connect/disconnect/exec/engage）
#   2. SSH用户     — SSH 登录用户名
#   3. IP地址      — 设备 IP（局域网 192.168.x.x 或 Tailscale 100.x.x.x）
#   4. SSH端口     — SSH 端口（通常 22）
#   5. 路径/Shell — 取决于用途：
#                    • nas 类型 → 要挂载的远程绝对路径
#                    • remote 类型 → 远程 shell 类型（如 powershell、bash）
#   6. MAC地址     — 安全验证字段，取值取决于网络类型：
#                    • 局域网设备 → MAC 地址（小写冒号分隔，如 aa:bb:cc:dd:ee:ff）
#                      连接前通过 ARP 表验证，防止仿冒
#                    • Tailscale 设备 → 填 "tailscale"
#                      跳过 MAC 验证，改用 tailscale ping 确认可达性
#   7. 用途        — nas=文件服务器挂载，remote=远程终端控制
#
# SSH 密钥：默认使用 ~/.ssh/id_rsa
# 可在 ~/.ssh/config 中按 Host 配置特定密钥
#
# 如何获取局域网设备的 MAC 地址：
#   在远程设备上运行：ip link（Linux）或 ifconfig（macOS/Linux）
#   或在本地：ping <IP> && arp -a | grep "<IP>"
#
# Tailscale 提示：
#   • 第 6 个字段填 "tailscale" 即可跳过 MAC 验证
#   • 确保本地已安装 Tailscale 并登录：tailscale status
#   • Tailscale 设备间 SSH 默认通过 TS key 认证，无需额外配置
#
# ── 示例（去掉 # 即可启用） ──
# "群晖NAS|alice|192.168.1.100|22|/volume1/data|aa:bb:cc:dd:ee:ff|nas"
# "pi4|pi|100.88.12.34|22|/home/pi/projects|tailscale|nas"
# "win-pc|admin|100.72.56.78|22|powershell|tailscale|remote"

REMOTE_DEVICES=(
    # ── 局域网设备（需 MAC 验证） ──
    # "devbox|alice|192.168.1.100|22|/data/projects|aa:bb:cc:dd:ee:ff"
    # "nas|bob|192.168.1.101|22|/volume1/data|11:22:33:44:55:66"

    # ── Tailscale 虚拟局域网设备 ──
    # "pi4|pi|100.88.12.34|22|/home/pi/projects|tailscale"
    # "server|deploy|100.72.56.78|22|/srv/data|tailscale"

    # ── 公司电脑 (wuce32 · Windows · 远程终端) ──
    # ⚠️ 远程类型，不挂载文件系统，改为 SSH 指令直发喵～
    "公司电脑|solavie|100.121.50.126|22|powershell|tailscale|remote"
)
