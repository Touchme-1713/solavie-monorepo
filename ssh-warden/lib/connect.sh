#!/bin/bash
# ============================================================================
# 🌐 连接管理 —— 测试连通性、快速 SSH、远程执行
# ============================================================================

# utils.sh 由 warden.sh 先加载，此处直接引用 WARDEN_DIR

# ============================================================================
# 🔍 检查服务器在线状态
# ============================================================================

check_online() {
    local host="$1"
    ping -c 1 -W 2 "$host" &>/dev/null
}

check_ssh_alive() {
    local user="$1" host="$2" port="$3"
    ssh -o ConnectTimeout=5 -o BatchMode=yes -p "$port" "${user}@${host}" "echo ok" 2>/dev/null | grep -q "ok"
}

# ============================================================================
# 📊 服务器状态详情
# ============================================================================

show_server_status() {
    local entry="$1"
    local alias user host port key_path note
    alias=$(get_server_alias "$entry")
    user=$(get_server_user "$entry")
    host=$(get_server_host "$entry")
    port=$(get_server_port "$entry")
    key_path=$(get_server_key "$entry")
    note=$(get_server_note "$entry")

    local online=false ssh_ok=false
    check_online "$host" && online=true
    check_ssh_alive "$user" "$host" "$port" && ssh_ok=true

    local icon online_str ssh_str key_str
    if $online; then
        online_str="${GREEN}在线${RST}"
    else
        online_str="${RED}离线${RST}"
    fi

    if $ssh_ok; then
        icon="${GREEN}🟢${RST}"
        ssh_str="${GREEN}✅ 已连通${RST}"
    elif $online; then
        icon="${BLUE}🔵${RST}"
        ssh_str="${YELLOW}❌ 未认证${RST}"
    else
        icon="⚫"
        ssh_str="${RED}无法连接${RST}"
    fi

    # 密钥状态
    if [ -f "${key_path:-$HOME/.ssh/id_ed25525}" ] || [ -f "$HOME/.ssh/id_ed25519" ]; then
        key_str="${GREEN}✅ 有密钥${RST}"
    else
        key_str="${RED}❌ 无密钥${RST}"
    fi

    echo -e "  ${icon} ${BOLD}${alias}${RST}"
    echo -e "     ${ICO_SRV} ${user}@${host}:${port}"
    [ -n "$note" ] && echo -e "     ${GRAY}📝 ${note}${RST}"
    echo -e "     🌐 在线: ${online_str}   🔗 SSH: ${ssh_str}   ${ICO_KEY} ${key_str}"
}

# ============================================================================
# 🌐 测试连接
# ============================================================================

cmd_status() {
    local alias="${1:-}"

    load_config

    if [ ${#WARDEN_SERVERS[@]} -eq 0 ]; then
        log_warn "登记册是空的喵~ 还没有服务器"
        log_info "使用 ${CYAN}ssh-warden add${RST} 添加第一台服务器吧~"
        return 0
    fi

    if [ -n "$alias" ]; then
        local entry
        entry=$(find_server "$alias") || {
            log_fail "未找到服务器：${alias}"
            return 1
        }
        log_title "📊 服务器状态 — ${alias}"
        show_server_status "$entry"
    else
        log_title "📊 全部服务器状态"
        for entry in "${WARDEN_SERVERS[@]}"; do
            local a
            a=$(get_server_alias "$entry")
            show_server_status "$entry"
            echo ""
        done
    fi
}

# ============================================================================
# 🔗 快速 SSH 连接
# ============================================================================

cmd_connect() {
    local alias="$1"

    if [ -z "$alias" ]; then
        log_fail "用法：ssh-warden connect <别名>"
        log_info "使用 ${CYAN}ssh-warden list${RST} 查看已登记的服务器"
        return 1
    fi

    load_config

    local entry
    entry=$(find_server "$alias") || {
        log_fail "未找到服务器：${alias}"
        return 1
    }

    local user host port
    user=$(get_server_user "$entry")
    host=$(get_server_host "$entry")
    port=$(get_server_port "$entry")

    log_srv "正在连接 ${alias} (${user}@${host}:${port}) ..."
    log_info "退出后自动回到本地喵~"
    log_raw ""

    # ── 写入活跃信号（供仪表盘识别远程别名） ──
    local active_file="${SSH_WARDEN_ACTIVE:-/tmp/ssh-warden-active}"
    local remote_info="${alias} (${user}@${host})"
    echo "$remote_info" > "$active_file"

    # SSH 连接（阻塞，退出后自动清理）
    ssh -p "$port" "${user}@${host}"
    local rc=$?

    # 清理活跃信号
    rm -f "$active_file"
    return $rc
}

# ============================================================================
# 🖥️ 远程执行
# ============================================================================

cmd_exec() {
    local alias="$1"
    shift 2>/dev/null

    if [ -z "$alias" ] || [ $# -eq 0 ]; then
        log_fail "用法：ssh-warden exec <别名> <命令...>"
        return 1
    fi

    load_config

    local entry
    entry=$(find_server "$alias") || {
        log_fail "未找到服务器：${alias}"
        return 1
    }

    local user host port
    user=$(get_server_user "$entry")
    host=$(get_server_host "$entry")
    port=$(get_server_port "$entry")

    local cmd="$*"
    log_info "远程执行 [${alias}] ${cmd}"
    log_separator

    ssh -o ConnectTimeout=10 -p "$port" "${user}@${host}" "$cmd"
    local rc=$?

    log_separator
    if [ "$rc" -eq 0 ]; then
        log_ok "执行完毕，退出码：${rc}"
    else
        log_fail "执行异常，退出码：${rc}"
    fi

    return $rc
}

# ============================================================================
# 🤖 Claude 快速操作（供 Claude Code 内部调用）
# ============================================================================

# 给 Claude 使用的快捷命令：连接指定服务器
claude_connect() {
    local alias="$1"
    load_config

    local entry
    entry=$(find_server "$alias") || {
        echo "❌ 未找到服务器：${alias}"
        return 1
    }

    local user host port
    user=$(get_server_user "$entry")
    host=$(get_server_host "$entry")
    port=$(get_server_port "$entry")

    echo "${user}@${host} -p ${port}"
}
