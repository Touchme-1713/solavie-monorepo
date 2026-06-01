# 🔌 macFUSE 内核扩展恢复指南

> macOS 26.5 (Darwin 25.5) 下加载 macFUSE kext，解决 SSHFS 挂载问题

---

## 当前状态

| 项目 | 状态 |
|------|------|
| ✅ Tailscale 连接 | `100.121.50.126` 可达 |
| ✅ SSH 连接 | `solavie@wuce32:22` 持久连接已建立 |
| ✅ macFUSE 已安装 | v5.2.0（`/Library/Filesystems/macfuse.fs`） |
| ❌ macFUSE kext 未加载 | 需要手动批准 ⬇️ |

macFUSE kext 位置（当前系统架构）：`/Library/Filesystems/macfuse.fs/Contents/Extensions/26/macfuse.kext`

---

## 恢复步骤

### 第 1 步：触发 kext 加载（唤醒系统批准弹窗）

```bash
sudo kextload /Library/Filesystems/macfuse.fs/Contents/Extensions/26/macfuse.kext
```

预计输出：会被 macOS 安全策略拒绝，但会创建批准请求。

### 第 2 步：在系统设置中允许 macFUSE

1. 打开 **系统设置 → 隐私与安全性**
2. 滑到最底部 **安全性** 部分
3. 找到关于 macFUSE 的提示信息，点击 **「允许」**

> ⚠️ 如果此处没有出现 macFUSE 的选项，先关闭系统设置，重试第 1 步后重新打开。

### 第 3 步：重新加载 kext

批准后再次运行：

```bash
sudo kextload /Library/Filesystems/macfuse.fs/Contents/Extensions/26/macfuse.kext
```

验证加载成功：

```bash
kextstat | grep -i fuse
# 应显示类似: com.osxfuse.kext.FUSE (3.x)
```

### 第 4 步：连接并挂载远程目录

```bash
# 连接 SSH（建立持久连接）
bash ~/Projects/claude-launcher/dashboard/remote-mount.sh connect 公司电脑

# 挂载远程文件系统
bash ~/Projects/claude-launcher/dashboard/remote-mount.sh mount 公司电脑

# 验证挂载
ls ~/Projects/remote/公司电脑/
```

### 第 5 步（可选）：卸载

```bash
bash ~/Projects/claude-launcher/dashboard/remote-mount.sh umount 公司电脑
bash ~/Projects/claude-launcher/dashboard/remote-mount.sh disconnect 公司电脑
```

---

## 设备配置参考

| 参数 | 值 |
|------|-----|
| 设备名 | 公司电脑 |
| 用户名 | solavie |
| Tailscale IP | 100.121.50.126 |
| SSH 端口 | 22 |
| 远程路径 | `C:\冯子东\WCKJ_log`（中文原路径） |
| SSHFS 挂载路径 | `C:/WCKJ_log`（junction，绕过中文编码问题） |
| 本地挂载点 | `~/Projects/remote/公司电脑/` |
| 验证方式 | Tailscale（自动跳过 MAC 验证） |
| SSH 密钥 | `~/.ssh/id_ed25519` |

---

## 排错

| 症状 | 可能原因 | 解决 |
|------|----------|------|
| `mount_macfuse: the file system is not available (1)` | kext 未加载 | 执行第 1-3 步 |
| `ssh: connect to host ... port 22: No route to host` | Tailscale 断连 | `tailscale ping 100.121.50.126` |
| `Permission denied (publickey)` | SSH 密钥未认证 | `ssh-copy-id solavie@100.121.50.126` |
| `No such file or directory` (含中文路径) | sshfs 编码问题 | 使用 junction 路径 `C:/WCKJ_log` |

---

## 关于中文路径的说明

Windows SSHFS/SFTP 对中文路径的支持有问题（编码传递不兼容），解决方案是在 Windows 上创建无中文的目录链接：

```cmd
# 在 Windows 上以管理员身份运行：
mklink /J C:\WCKJ_log "C:\冯子东\WCKJ_log"
```

然后 SSHFS 挂载时使用 `C:/WCKJ_log` 即可正常访问。Windows junction 是透明的，删除、新建文件都会同步到原目录。
