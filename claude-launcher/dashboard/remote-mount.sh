#!/bin/bash
# ============================================================================
# 🌐 远程设备挂载管理 —— IP + MAC 地址双重验证
# 用法: remote-mount.sh <command> [device_name]
#
# 命令:
#   mount     <设备名>    🔗 SSHFS 挂载
#   umount    <设备名>    🔌 卸载
#   connect   <设备名>    🌐 持久 SSH 连接
#   disconnect<设备名>    ❌ 断开 SSH
#   status                📋 查看全部设备状态
#   status-line           📊 单行状态（供仪表盘用）
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/remote-config.sh"

# SSH ControlMaster 持久连接路径
CONTROL_PATH="$HOME/.ssh/cm-%r@%h:%p"

# ── 颜色 ──
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
GRAY='\033[90m'
NC='\033[0m'

# ============================================================================
# 🔍 MAC 地址验证（核心安全逻辑）
# ============================================================================

verify_mac() {
    local ip="$1" expected_mac="$2"

    # 先 ping 让 ARP 表刷新
    ping -c 1 -W 2 "$ip" &>/dev/null || true

    # 从 ARP 表获取实际 MAC
    local actual_mac
    actual_mac=$(arp -a 2>/dev/null | grep "($ip)" | head -1 | awk '{print $4}')

    if [ -z "$actual_mac" ]; then
        echo -e "${RED}❌ 无法获取 $ip 的 MAC 地址（设备可能离线）${NC}"
        return 1
    fi

    # 统一转小写比较
    actual_mac=$(echo "$actual_mac" | tr '[:upper:]' '[:lower:]')
    expected_mac=$(echo "$expected_mac" | tr '[:upper:]' '[:lower:]')

    if [ "$actual_mac" != "$expected_mac" ]; then
        echo -e "${RED}❌ MAC 地址不匹配！拒绝连接${NC}"
        echo -e "  期望: ${expected_mac}"
        echo -e "  实际: ${actual_mac}"
        echo -e "  ${YELLOW}⚠  设备可能被仿冒或网卡已更换${NC}"
        echo -e "  ${YELLOW}  如果确认是合法更换，请更新 remote-config.sh 中的 MAC${NC}"
        return 1
    fi

    echo -e "${GREEN}✅ MAC 地址验证通过${NC}"
    return 0
}

# ============================================================================
# 📋 设备解析与查找
# ============================================================================

# 解析设备配置字符串，输出管道分隔字段
parse_device() {
    local entry="$1"
    # 格式: name|user|ip|port|path|mac
    local IFS='|'
    read -r name user ip port path mac <<< "$entry"
    echo "$name|$user|$ip|$port|$path|$mac"
}

# 按名称或 IP 查找设备
find_device() {
    local search="$1"

    for entry in "${REMOTE_DEVICES[@]}"; do
        local name="${entry%%|*}"
        local ip
        ip=$(echo "$entry" | cut -d'|' -f3)

        if [ "$name" = "$search" ] || [ "$ip" = "$search" ]; then
            echo "$entry"
            return 0
        fi
    done

    return 1
}

# ============================================================================
# 🔗 挂载与卸载
# ============================================================================

cmd_mount() {
    local name="$1"
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 mount <设备名>${NC}"; return 1; }

    local entry
    entry=$(find_device "$name") || { echo -e "${RED}❌ 未找到设备: $name${NC}"; return 1; }

    IFS='|' read -r name user ip port path mac <<< "$(parse_device "$entry")"
    local mount_point="$REMOTE_MOUNT_BASE/$name"

    # 检查是否已挂载
    mount | grep -qF "$mount_point" && {
        echo -e "${GREEN}✅ $name 已挂载于 $mount_point${NC}"
        return 0
    }

    echo -e "${CYAN}🔍 正在验证 $name ($ip) ...${NC}"
    verify_mac "$ip" "$mac" || return 1

    # 确保挂载点存在
    mkdir -p "$mount_point"

    echo -e "${CYAN}🔗 正在挂载 $name → ${mount_point} ...${NC}"

    # 建立 SSH ControlMaster 连接（加速后续操作）
    ssh -fN -o ControlMaster=yes -o ControlPath="$CONTROL_PATH" \
        -p "$port" "${user}@${ip}" 2>/dev/null || true

    # SSHFS 挂载
    if sshfs -p "$port" \
        -o ControlPath="$CONTROL_PATH" \
        -o follow_symlinks,allow_other,volname="$name" \
        -o reconnect,ServerAliveInterval=15 \
        "${user}@${ip}:${path}" "$mount_point" 2>&1; then
        echo -e "${GREEN}✅ 已挂载 $name → $mount_point${NC}"
        echo -e "  📂 ${CYAN}$mount_point${NC}"
        echo -e "  ${GRAY}之后可直接在 \$HOME/Projects/remote/$name 下操作文件${NC}"
    else
        echo -e "${RED}❌ 挂载失败！${NC}"
        echo -e "  ${YELLOW}💡 需要安装 sshfs: brew install macfuse sshfs${NC}"
        return 1
    fi
}

cmd_umount() {
    local name="$1"
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 umount <设备名>${NC}"; return 1; }

    local mount_point="$REMOTE_MOUNT_BASE/$name"

    if mount | grep -qF "$mount_point"; then
        echo -e "${CYAN}🔌 正在卸载 $name ...${NC}"
        # 尝试多种卸载方式
        umount "$mount_point" 2>/dev/null || fusermount -u "$mount_point" 2>/dev/null || {
            # macOS 兜底
            local disk_id
            disk_id=$(df "$mount_point" 2>/dev/null | tail -1 | awk '{print $1}')
            [ -n "$disk_id" ] && diskutil unmount "$disk_id" &>/dev/null || true
        }
        echo -e "${GREEN}✅ 已卸载 $name${NC}"
    else
        echo -e "${YELLOW}ℹ️  $name 未挂载${NC}"
    fi
}

# ============================================================================
# 🌐 SSH 连接管理
# ============================================================================

cmd_connect() {
    local name="$1"
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 connect <设备名>${NC}"; return 1; }

    local entry
    entry=$(find_device "$name") || { echo -e "${RED}❌ 未找到设备: $name${NC}"; return 1; }

    IFS='|' read -r name user ip port path mac <<< "$(parse_device "$entry")"

    echo -e "${CYAN}🔍 正在验证 $name ($ip) ...${NC}"
    verify_mac "$ip" "$mac" || return 1

    echo -e "${CYAN}🌐 正在连接 $name (${user}@${ip}) ...${NC}"
    if ssh -fN -o ControlMaster=yes -o ControlPath="$CONTROL_PATH" \
        -p "$port" "${user}@${ip}" 2>&1; then
        echo -e "${GREEN}✅ 已建立持久 SSH 连接: $name${NC}"
    else
        echo -e "${RED}❌ 连接失败，请检查：${NC}"
        echo -e "  ${YELLOW}  - 设备是否开机${NC}"
        echo -e "  ${YELLOW}  - SSH 服务是否运行${NC}"
        echo -e "  ${YELLOW}  - 用户名和密码/密钥是否正确${NC}"
        return 1
    fi
}

cmd_disconnect() {
    local name="$1"
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 disconnect <设备名>${NC}"; return 1; }

    local entry
    entry=$(find_device "$name") || { echo -e "${RED}❌ 未找到设备: $name${NC}"; return 1; }

    IFS='|' read -r name user ip port path mac <<< "$(parse_device "$entry")"

    echo -e "${CYAN}🔌 正在断开 $name ...${NC}"
    if ssh -O stop -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null; then
        echo -e "${GREEN}✅ 已断开 $name${NC}"
    else
        echo -e "${YELLOW}ℹ️  $name 未建立持久连接${NC}"
    fi
}

# ============================================================================
# 📋 状态显示
# ============================================================================

cmd_status() {
    echo -e "${CYAN}🌐 远程设备状态${NC}"
    echo -e "${GRAY}────────────────────────────────────────${NC}"

    if [ ${#REMOTE_DEVICES[@]} -eq 0 ]; then
        echo -e "  ${YELLOW}(未配置任何远程设备)${NC}"
        echo -e "  编辑 ${GRAY}remote-config.sh${NC} 添加设备喵～"
        return 0
    fi

    for entry in "${REMOTE_DEVICES[@]}"; do
        IFS='|' read -r name user ip port path mac <<< "$(parse_device "$entry")"
        local mount_point="$REMOTE_MOUNT_BASE/$name"

        # 检查挂载状态
        local mounted=false
        mount | grep -qF "$mount_point" && mounted=true

        # 检查 SSH ControlMaster 连接
        local ssh_alive=false
        ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null && ssh_alive=true

        # ARP 检测设备在线
        local online=false
        ping -c 1 -W 1 "$ip" &>/dev/null && online=true

        local icon status_txt
        if $mounted; then
            icon="🟢"
            status_txt="已挂载"
        elif $ssh_alive; then
            icon="🟡"
            status_txt="SSH 已连接"
        elif $online; then
            icon="🔵"
            status_txt="在线（未连接）"
        else
            icon="⚫"
            status_txt="离线"
        fi

        echo -e "  ${icon} ${CYAN}${name}${NC} (${user}@${ip}:${port})"
        echo -e "     📂 ${path}"
        echo -e "     🖥️  期望 MAC: ${mac}"
        $mounted && echo -e "     📍 本地: ${mount_point}"
        echo -e "     状态: ${status_txt}"
        echo ""
    done

    echo -e "${GRAY}使用: $0 <mount|umount|connect|disconnect> <设备名>${NC}"
}

# ============================================================================
# 📊 仪表盘用单行状态
# ============================================================================

cmd_status_line() {
    local result=""

    for entry in "${REMOTE_DEVICES[@]}"; do
        local name="${entry%%|*}"
        local ip
        ip=$(echo "$entry" | cut -d'|' -f3)
        local mount_point="$REMOTE_MOUNT_BASE/$name"

        if mount | grep -qF "$mount_point" 2>/dev/null; then
            echo "🌐 ${name} (${ip}) ✅"
            return
        fi
    done

    echo "🌐 远程设备：未连接"
}

# ============================================================================
# 🚀 主命令分发
# ============================================================================

case "${1:-}" in
    mount|m)
        cmd_mount "${2:-}"
        ;;
    umount|unmount|u)
        cmd_umount "${2:-}"
        ;;
    connect|c)
        cmd_connect "${2:-}"
        ;;
    disconnect|d)
        cmd_disconnect "${2:-}"
        ;;
    status|s|st)
        cmd_status
        ;;
    status-line|sl)
        cmd_status_line
        ;;
    *)
        echo -e "${CYAN}🌐 远程设备管理 (IP + MAC 双重验证)${NC}"
        echo ""
        echo "用法: $0 <command> [设备名]"
        echo ""
        echo "命令:"
        echo "  mount     <设备名>   🔗 SSHFS 挂载"
        echo "  umount    <设备名>   🔌 卸载"
        echo "  connect   <设备名>   🌐 持久 SSH 连接"
        echo "  disconnect<设备名>   ❌ 断开 SSH"
        echo "  status              📋 查看全部设备状态"
        echo "  status-line         📊 单行状态（给仪表盘用）"
        echo ""
        if [ ${#REMOTE_DEVICES[@]} -gt 0 ]; then
            echo "已配置设备: ${#REMOTE_DEVICES[@]} 个"
            for entry in "${REMOTE_DEVICES[@]}"; do
                echo "  - ${entry%%|*}"
            done
        fi
        ;;
esac
