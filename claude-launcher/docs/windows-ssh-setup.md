# 🪟 Windows SSH 服务配置指南

> 用于远程挂载系统（Tailscale + SSHFS）的 Windows 端配置

---

## 1️⃣ 检查 OpenSSH Server 状态

以 **管理员身份** 打开 PowerShell，运行：

```powershell
Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*'
```

如果已安装，会显示 `State: Installed`。

---

## 2️⃣ 安装 OpenSSH Server

如未安装，继续在管理员 PowerShell 中运行：

```powershell
# 安装 OpenSSH Server
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0

# 启动 SSH 服务
Start-Service sshd

# 设为开机自动启动
Set-Service -Name sshd -StartupType 'Automatic'

# 确认服务已运行
Get-Service sshd
```

---

## 3️⃣ 防火墙放行 SSH 端口

```powershell
New-NetFirewallRule -Name sshd `
    -DisplayName 'OpenSSH Server (sshd)' `
    -Enabled True `
    -Direction Inbound `
    -Protocol TCP `
    -Action Allow `
    -LocalPort 22
```

---

## 4️⃣ 创建专用 SSH 用户（可选）

如尚未创建 `solavie` 用户：

```powershell
net user solavie so@lavie123 /add
```

---

## 5️⃣ 验证安装

**本地测试（在 Windows 上）：**

```powershell
ssh solavie@localhost
```

**远程测试（在 MacBook 上）：**

```bash
ssh -o ConnectTimeout=10 solavie@100.121.50.126
```

---

## 6️⃣ 确认 Tailscale 状态

```powershell
tailscale status
```

确保能看到 `touchme-macbook` 设备在线。

---

## 7️⃣ 常见问题排错

| 问题 | 解决方法 |
|------|---------|
| SSH 连接超时 | 检查 Windows 防火墙是否放行 22 端口 |
| Tailscale ping 无回复 | Windows 防火墙可能阻止 ICMP，检查 Tailscale 服务是否运行 |
| 认证失败 | 确认用户名密码正确，或检查 SSH 密钥配置 |
| 服务未运行 | 管理员 PowerShell 运行 `Start-Service sshd` |
