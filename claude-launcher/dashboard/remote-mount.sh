#!/bin/bash
# ============================================================================
# 🌐 远程设备管理 —— 按用途分流（NAS 挂载 / 远程终端）
# 用法: remote-mount.sh <command> [device_name] [args...]
#
# NAS 类型命令:
#   mount     <设备名>    🔗 SSHFS 挂载
#   umount    <设备名>    🔌 卸载
#
# 远程终端类型命令:
#   exec      <设备名> <命令>  🖥️ 在远程终端执行命令
#   engage    <设备名>        🚀 进入远控模式
#   disengage [设备名]        ⏹ 退出远控模式
#
# 通用命令:
#   connect   <设备名>    🌐 持久 SSH 连接
#   disconnect<设备名>    ❌ 断开 SSH
#   status                📋 查看全部设备状态
#   status-line           📊 设备列表（供仪表盘用）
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
# 🌐 Tailscale 检测
# ============================================================================

# 判断 IP 是否为 Tailscale 网段（CGNAT 100.x.x.x）
is_tailscale_ip() {
    local ip="$1"
    # Tailscale 使用 100.64.0.0/10 网段，即 100.x.x.x
    [[ "$ip" =~ ^100\.([0-9]{1,3}\.){2}[0-9]{1,3}$ ]]
}

# 判断配置中是否标记为 Tailscale 设备
is_tailscale_device() {
    local mac="$1"
    [ "$mac" = "tailscale" ]
}

# Tailscale 连通性检查
tailscale_ping_check() {
    local ip="$1"
    local name="${2:-$ip}"

    echo -e "${CYAN}🔵 正在通过 Tailscale 检测 $name ($ip) ...${NC}"

    # 先确认 tailscale 是否在运行
    if ! command -v tailscale &>/dev/null; then
        echo -e "${RED}❌ 未找到 tailscale 命令，请先安装：brew install tailscale${NC}"
        return 1
    fi

    if ! tailscale status 2>/dev/null | grep -qF "$ip"; then
        echo -e "${YELLOW}⚠️  $ip 未出现在 Tailscale 设备列表中${NC}"
        echo -e "  运行 ${CYAN}tailscale status${NC} 查看当前在线设备"
        return 1
    fi

    # 用 tailscale ping 确认可达（走 DERP 中继也能通）
    if tailscale ping -c 1 --timeout 3s "$ip" &>/dev/null; then
        echo -e "${GREEN}✅ Tailscale 可达: $name ($ip)${NC}"
        return 0
    else
        echo -e "${RED}❌ Tailscale 无法到达 $ip${NC}"
        echo -e "  ${YELLOW}💡 检查设备是否在线、是否登录同一 Tailnet${NC}"
        return 1
    fi
}

# ============================================================================
# 🔍 macFUSE 状态检测（SSHFS 挂载依赖）
# ============================================================================

check_macfuse() {
    local name="${1:-}"

    if ! command -v sshfs &>/dev/null; then
        echo -e "${RED}❌ sshfs 未安装${NC}"
        echo -e "  ${YELLOW}💡 安装: brew install macfuse sshfs${NC}"
        return 1
    fi

    if kextstat 2>/dev/null | grep -qi fuse || \
       [ -d "/Library/Filesystems/macfuse.fs" ] && \
       ls /Library/Filesystems/macfuse.fs/Contents/PlugIns/macfuse.kext &>/dev/null 2>&1; then
        local kext_loaded
        kext_loaded=$(kextstat 2>/dev/null | grep -i "fuse" | head -1 | awk '{print $NF}')
        if [ -n "$kext_loaded" ]; then
            [ -n "$name" ] && echo -e "${GREEN}✅ macFUSE 已加载 (${kext_loaded})${NC}"
            return 0
        fi
    fi

    # macFUSE 已安装但内核扩展未加载
    if [ -d "/Library/Filesystems/macfuse.fs" ]; then
        [ -n "$name" ] && echo -e "${YELLOW}⚠️  macFUSE 已安装但内核扩展未加载${NC}"
        [ -n "$name" ] && echo -e "  ${YELLOW}💡 解决方法：${NC}"
        [ -n "$name" ] && echo -e "  ${GRAY}  1. 重启电脑，在弹窗中点击「允许」macFUSE${NC}"
        [ -n "$name" ] && echo -e "  ${GRAY}  2. 或在终端执行: sudo kextload /Library/Filesystems/macfuse.fs/Contents/PlugIns/macfuse.kext${NC}"
        [ -n "$name" ] && echo -e "  ${GRAY}  3. 或打开「系统设置 → 隐私与安全性」手动授权${NC}"
        return 1
    fi

    # macFUSE 完全未安装
    [ -n "$name" ] && echo -e "${RED}❌ macFUSE 未安装${NC}"
    [ -n "$name" ] && echo -e "  ${YELLOW}💡 安装: brew install macfuse sshfs${NC}"
    return 1
}

# ============================================================================
# 🔍 MAC 地址验证（核心安全逻辑）
# ============================================================================

verify_mac() {
    local ip="$1" expected_mac="$2"

    # ── Tailscale 设备：跳过 ARP/MAC 验证，用 tailscale ping ──
    if is_tailscale_ip "$ip" || is_tailscale_device "$expected_mac"; then
        tailscale_ping_check "$ip" || return 1
        return 0
    fi

    # ── 局域网设备：ARP + MAC 双重验证 ──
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
    # 格式: name|user|ip|port|path|mac|type
    local IFS='|'
    read -r name user ip port path mac type <<< "$entry"
    type="${type:-nas}"  # 未指定用途时默认 nas（向下兼容）
    echo "$name|$user|$ip|$port|$path|$mac|$type"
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
        check_macfuse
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

    IFS='|' read -r name user ip port path mac type <<< "$(parse_device "$entry")"

    echo -e "${CYAN}🔌 正在断开 $name ...${NC}"
    if ssh -O stop -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null; then
        echo -e "${GREEN}✅ 已断开 $name${NC}"
    else
        echo -e "${YELLOW}ℹ️  $name 未建立持久连接${NC}"
    fi
}

# ============================================================================
# 🖥️ 远程终端执行
# ============================================================================

cmd_exec() {
    local name="$1"
    shift 2>/dev/null
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 exec <设备名> <命令...>${NC}"; return 1; }
    [ $# -eq 0 ] && { echo -e "${RED}❌ 请指定要执行的命令${NC}"; return 1; }

    local entry
    entry=$(find_device "$name") || { echo -e "${RED}❌ 未找到设备: $name${NC}"; return 1; }

    IFS='|' read -r name user ip port path mac type <<< "$(parse_device "$entry")"

    local cmd="$*"
    echo -e "${CYAN}🖥️  远程执行 [${name}] ${cmd}${NC}"
    echo -e "${GRAY}─── 远程输出 ───${NC}"
    ssh -o ControlPath="$CONTROL_PATH" -p "$port" "${user}@${ip}" "$cmd"
    local rc=$?
    echo -e "${GRAY}─── 退出码: ${rc} ───${NC}"
    return $rc
}

# ============================================================================
# 🚀 远控模式管理
# ============================================================================

ENGAGE_FILE="/tmp/claude-remote-engaged.json"

cmd_engage() {
    local name="$1"
    [ -z "$name" ] && { echo -e "${RED}❌ 用法: $0 engage <设备名>${NC}"; return 1; }

    local entry
    entry=$(find_device "$name") || { echo -e "${RED}❌ 未找到设备: $name${NC}"; return 1; }

    IFS='|' read -r name user ip port path mac type <<< "$(parse_device "$entry")"

    # 只允许 remote 类型
    if [ "$type" != "remote" ]; then
        echo -e "${RED}❌ $name 是 [${type}] 类型设备，不支持远控模式${NC}"
        echo -e "  ${YELLOW}仅 [remote] 类型的远程终端可使用远控喵～${NC}"
        return 1
    fi

    # 检查 SSH 连接，不存在则自动建立
    if ! ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null; then
        echo -e "${YELLOW}⚠️  未建立 SSH 持久连接，正在连接...${NC}"
        ssh -fN -o ControlMaster=yes -o ControlPath="$CONTROL_PATH" \
            -p "$port" "${user}@${ip}" || {
            echo -e "${RED}❌ SSH 连接失败${NC}"
            return 1
        }
    fi

    # 写入远控标记文件
    cat > "$ENGAGE_FILE" <<EOF
{
  "device": "$name",
  "user": "$user",
  "ip": "$ip",
  "port": $port,
  "shell": "$path",
  "engaged_at": "$(date +%Y-%m-%dT%H:%M:%S)",
  "type": "remote"
}
EOF

    echo -e "${GREEN}✅ 已进入远控模式: ${CYAN}${name}${NC}${NC}"
    echo -e "  ${YELLOW}💡 现在使用 ${CYAN}exec${NC} 发送指令到远程设备${NC}"
    echo -e "  ${YELLOW}💡 使用 ${CYAN}disengage${NC} 退出远控模式${NC}"
}

cmd_disengage() {
    local name="${1:-}"

    if [ ! -f "$ENGAGE_FILE" ]; then
        echo -e "${YELLOW}ℹ️  当前未在远控模式${NC}"
        return 0
    fi

    local current_device
    current_device=$(jq -r '.device // ""' "$ENGAGE_FILE" 2>/dev/null)

    if [ -n "$name" ] && [ "$name" != "$current_device" ]; then
        echo -e "${YELLOW}⚠️  当前远控设备是 ${CYAN}${current_device}${NC}，不是 ${name}${NC}"
        return 1
    fi

    rm -f "$ENGAGE_FILE"
    echo -e "${GREEN}✅ 已退出远控模式${NC}"
    echo -e "  ${YELLOW}💡 已回到本地操作喵～${NC}"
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
        echo ""
    else
        for entry in "${REMOTE_DEVICES[@]}"; do
            IFS='|' read -r name user ip port path mac type <<< "$(parse_device "$entry")"
            type="${type:-nas}"
            local mount_point="$REMOTE_MOUNT_BASE/$name"
            local is_ts=false
            is_tailscale_ip "$ip" || is_tailscale_device "$mac" && is_ts=true

            # ── SSH 连接检查 ──
            local ssh_alive=false
            ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null && ssh_alive=true

            # ── 在线检测 ──
            local online=false
            if $is_ts; then
                tailscale ping -c 1 --timeout 2s "$ip" &>/dev/null && online=true
            else
                ping -c 1 -W 1 "$ip" &>/dev/null && online=true
            fi

            # ── 用途标签 ──
            local type_tag net_tag
            $is_ts && net_tag="🌐 Tailscale" || net_tag=""
            if [ "$type" = "nas" ]; then
                type_tag="${GREEN}[NAS]${NC}"
            elif [ "$type" = "remote" ]; then
                type_tag="${CYAN}[REMOTE]${NC}"
            else
                type_tag="${YELLOW}[${type}]${NC}"
            fi

            # ── 状态行 ──
            local icon
            if $ssh_alive; then
                icon="${GREEN}🟢${NC}"
            elif $online; then
                icon="${BLUE}🔵${NC}"
            else
                icon="⚫"
            fi

            echo -e "  ${icon} ${type_tag} ${CYAN}${name}${NC} (${user}@${ip}:${port})"

            if [ "$type" = "nas" ]; then
                # ── NAS 类型：显示挂载状态 ──
                local mounted=false
                mount | grep -qF "$mount_point" && mounted=true
                local mount_status
                $mounted && mount_status="${GREEN}✅ 已挂载${NC}" || mount_status="${RED}❌ 未挂载${NC}"
                echo -e "     📂 ${path}  →  📍 ${mount_point}"
                echo -e "     🔗 SSH: $($ssh_alive && echo "${GREEN}✅${NC}" || echo "${RED}❌${NC}")   📁 挂载: ${mount_status}   🖥️  $($online && echo "${GREEN}在线${NC}" || echo "${RED}离线${NC}")"
            elif [ "$type" = "remote" ]; then
                # ── Remote 类型：显示远控状态 ──
                local engaged=false
                [ -f "$ENGAGE_FILE" ] && [ "$(jq -r '.device // ""' "$ENGAGE_FILE" 2>/dev/null)" = "$name" ] && engaged=true
                local engage_status
                $engaged && engage_status="${GREEN}🚀 远控中${NC}" || engage_status="${YELLOW}💤 未激活${NC}"
                echo -e "     🖥️ Shell: ${path}  ${net_tag}"
                echo -e "     🔗 SSH: $($ssh_alive && echo "${GREEN}✅${NC}" || echo "${RED}❌${NC}")   🚀 远控: ${engage_status}   🖥️  $($online && echo "${GREEN}在线${NC}" || echo "${RED}离线${NC}")"
            fi

            echo ""
        done
    fi

    # ── Tailscale 网络概览 ──
    if command -v tailscale &>/dev/null; then
        local ts_devices
        ts_devices=$(tailscale status 2>/dev/null | head -20) || true
        if [ -n "$ts_devices" ]; then
            local ts_count ts_self
            ts_count=$(echo "$ts_devices" | grep -v '^#' | wc -l | tr -d ' ')
            ts_self=$(echo "$ts_devices" | head -1 | awk '{print $2}')
            echo -e "${CYAN}🔵 Tailscale 网络概览${NC}"
            echo -e "  ${GRAY}Tailnet 设备总数: ${ts_count}${NC}"
            echo -e "  ${GRAY}本机: ${ts_self}${NC}"
            echo -e "  运行 ${CYAN}tailscale status${NC} 查看全部"
        fi
        echo ""
    fi

    # ── 远控模式提示 ──
    if [ -f "$ENGAGE_FILE" ]; then
        local ed
        ed=$(jq -r '.device // "?"' "$ENGAGE_FILE" 2>/dev/null)
        echo -e "${GREEN}🚀 当前会话处于远控模式: ${CYAN}${ed}${NC}${NC}"
        echo -e "  ${YELLOW}使用 disengage 退出远控喵～${NC}"
        echo ""
    fi

    echo -e "${GRAY}常用命令: mount|umount (NAS) / exec|engage|disengage (REMOTE) / connect|disconnect (通用)${NC}"
}

# ============================================================================
# 📊 仪表盘用单行状态
# ============================================================================

cmd_status_line() {
    # ── 远控模式优先 ──
    if [ -f "$ENGAGE_FILE" ]; then
        local device
        device=$(jq -r '.device // "?"' "$ENGAGE_FILE" 2>/dev/null)
        echo "🚀 远控中: ${device}"
        return
    fi

    local has_mount=false has_ssh=false has_ts_online=false

    for entry in "${REMOTE_DEVICES[@]}"; do
        local name="${entry%%|*}"
        local rest="${entry#*|}"
        local user="${rest%%|*}"; rest="${rest#*|}"
        local ip="${rest%%|*}"; rest="${rest#*|}"
        local port="${rest%%|*}"; rest="${rest#*|}"
        local path="${rest%%|*}"; rest="${rest#*|}"
        local mac="${rest%%|*}"; rest="${rest#*|}"
        local type="${rest%%|*}"
        type="${type:-nas}"

        local mount_point="$REMOTE_MOUNT_BASE/$name"

        # 检查 SSH
        local ssh_ok=false
        ssh -O check -o ControlPath="$CONTROL_PATH" "${user}@${ip}" 2>/dev/null && ssh_ok=true

        if [ "$type" = "nas" ] && $ssh_ok; then
            if mount | grep -qF "$mount_point" 2>/dev/null; then
                echo "📁 ${name} (${ip}) ✅"
                return
            fi
            $has_mount=true
        fi

        if [ "$type" = "remote" ] && $ssh_ok; then
            echo "🖥️ ${name} (${ip})"
            return
        fi

        $ssh_ok && $has_ssh=true
    done

    # 无挂载/SSH，看 Tailscale
    if command -v tailscale &>/dev/null; then
        local ts_online
        ts_online=$(tailscale status 2>/dev/null | grep -v '^#' | grep -v '($' | wc -l | tr -d ' ') || true
        if [ -n "$ts_online" ] && [ "$ts_online" -gt 0 ]; then
            echo "🌐 Tailscale · ${ts_online} 在线"
            return
        fi
    fi

    echo "🌐 未连接"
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
    exec|e)
        shift; cmd_exec "$@"
        ;;
    engage|en)
        cmd_engage "${2:-}"
        ;;
    disengage|dg)
        cmd_disengage "${2:-}"
        ;;
    status|s|st)
        cmd_status
        ;;
    status-line|sl)
        cmd_status_line
        ;;
    *)
        echo -e "${CYAN}🌐 远程设备管理 (按用途分流)${NC}"
        echo ""
        echo "用法: $0 <command> [设备名] [参数...]"
        echo ""
        echo "NAS 类型命令:"
        echo "  mount     <设备名>   🔗 SSHFS 挂载"
        echo "  umount    <设备名>   🔌 卸载"
        echo ""
        echo "远程终端类型命令:"
        echo "  exec      <设备名>   🖥️ 在远程终端执行命令"
        echo "  engage    <设备名>   🚀 进入远控模式"
        echo "  disengage [设备名]   ⏹ 退出远控模式"
        echo ""
        echo "通用命令:"
        echo "  connect   <设备名>   🌐 持久 SSH 连接"
        echo "  disconnect<设备名>   ❌ 断开 SSH"
        echo "  status              📋 查看全部设备状态"
        echo "  status-line         📊 设备列表（给仪表盘用）"
        echo ""
        echo ""
        if [ ${#REMOTE_DEVICES[@]} -gt 0 ]; then
            echo "已配置设备: ${#REMOTE_DEVICES[@]} 个"
            for entry in "${REMOTE_DEVICES[@]}"; do
                echo "  - ${entry%%|*}"
            done
        else
            echo -e "  ${YELLOW}（未配置任何远程设备）${NC}"
            echo "  编辑 remote-config.sh 添加设备喵～"
            if command -v tailscale &>/dev/null; then
                echo ""
                echo -e "  ${CYAN}🔵 检测到已安装 Tailscale${NC}"
                echo "  在配置中将第 6 个字段设为 tailscale 即可跳过 MAC 验证"
            fi
        fi
        ;;
esac
