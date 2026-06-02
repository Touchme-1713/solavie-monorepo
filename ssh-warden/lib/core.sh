#!/bin/bash
# ============================================================================
# 📦 核心功能 —— 登记、删除、列出服务器
# ============================================================================

# utils.sh / key.sh / connect.sh 均由 warden.sh 先加载

# ============================================================================
# ➕ 登记新服务器（全流程：密钥检查 → 生成 → 复制 → 测试 → 保存）
# ============================================================================

cmd_add() {
    log_title "➕ 登记新服务器"

    load_config

    # ── 第1步：收集信息 ──────────────────────────────────────────────
    log_step 1 "请输入服务器信息"

    local alias user host port note
    alias=$(prompt_input "服务器别名" "")
    [ -z "$alias" ] && { log_fail "别名不能为空喵~"; return 1; }

    # 检查别名是否已存在
    if find_server "$alias" &>/dev/null; then
        log_warn "别名「${alias}」已存在！"
        if ! confirm "是否覆盖？" "N"; then
            log_info "取消操作"
            return 1
        fi
        # 删除旧条目
        local new_servers=()
        for entry in "${WARDEN_SERVERS[@]}"; do
            local ea="${entry%%|*}"
            [ "$ea" != "$alias" ] && new_servers+=("$entry")
        done
        WARDEN_SERVERS=("${new_servers[@]}")
    fi

    user=$(prompt_input "SSH 用户" "root")
    local default_host=""
    host=$(prompt_input "主机地址（IP 或域名）" "$default_host")
    [ -z "$host" ] && { log_fail "主机地址不能为空喵~"; return 1; }

    local default_port="22"
    port=$(prompt_input "SSH 端口" "$default_port")
    note=$(prompt_input "备注（可选）" "")

    log_separator

    # ── 第2步：检查密钥 ──────────────────────────────────────────────
    log_step 2 "检查 SSH 密钥"

    if has_key; then
        log_ok "已有 SSH 密钥对：${DEFAULT_KEY}"
    else
        log_warn "未检测到 SSH 密钥对！"
        log_raw ""
        if confirm "是否现在生成 Ed25519 密钥对？（推荐）" "Y"; then
            cmd_keygen || return 1
        else
            log_warn "跳过密钥生成，后续连接可能需要密码认证喵~"
        fi
    fi

    log_separator

    # ── 第3步：复制公钥到服务器 ─────────────────────────────────────
    log_step 3 "配置免密码登录"
    log_info "需要将公钥复制到目标服务器才能免密码登录喵~"

    if confirm "是否复制公钥到 ${alias}？" "Y"; then
        # 使用 keycopy 功能
        cmd_keycopy "$alias"
        log_separator
    fi

    # ── 第4步：测试连接 ──────────────────────────────────────────────
    log_step 4 "测试 SSH 连接"

    if confirm "是否测试连接 ${alias}？" "Y"; then
        log_info "正在测试 ${user}@${host}:${port} ..."
        log_raw ""

        if check_online "$host"; then
            log_ok "服务器 ${host} 在线~"
        else
            log_warn "服务器 ${host} ping 无响应（可能禁 ping）"
        fi

        if check_ssh_alive "$user" "$host" "$port"; then
            log_ok "SSH 连接成功！免密码登录已生效喵~ 🎉"
        else
            log_warn "SSH 连接失败，可能需要手动配置密钥"
            log_info "请手动运行：${CYAN}ssh-copy-id -p ${port} ${user}@${host}${RST}"
        fi
    fi

    log_separator

    # ── 第5步：保存 ──────────────────────────────────────────────────
    log_step 5 "保存到登记册"

    # 默认密钥路径
    local key_path="$DEFAULT_KEY"

    # 构建条目：alias|user|host|port|key_path|note
    local entry="${alias}|${user}|${host}|${port}|${key_path}|${note}"

    WARDEN_SERVERS+=("$entry")
    save_config

    log_raw ""
    log_done "服务器「${alias}」已登记完成喵~ 🦞"
    log_info "下次连接只需：${CYAN}ssh-warden connect ${alias}${RST}"
}

# ============================================================================
# ❌ 删除服务器
# ============================================================================

cmd_remove() {
    local alias="$1"

    if [ -z "$alias" ]; then
        log_fail "用法：ssh-warden remove <别名>"
        log_info "使用 ${CYAN}ssh-warden list${RST} 查看已登记的服务器"
        return 1
    fi

    load_config

    local found=false
    local new_servers=()

    for entry in "${WARDEN_SERVERS[@]}"; do
        local ea="${entry%%|*}"
        if [ "$ea" = "$alias" ]; then
            found=true
            log_warn "即将删除服务器「${alias}」"
            if ! confirm "确定要删除吗？" "N"; then
                log_info "取消删除"
                return 0
            fi
        else
            new_servers+=("$entry")
        fi
    done

    if ! $found; then
        log_fail "未找到服务器：${alias}"
        return 1
    fi

    WARDEN_SERVERS=("${new_servers[@]}")
    save_config
    log_ok "服务器「${alias}」已删除喵~"
}

# ============================================================================
# 📋 列出所有服务器
# ============================================================================

cmd_list() {
    log_title "📋 服务器登记册"

    load_config

    if [ ${#WARDEN_SERVERS[@]} -eq 0 ]; then
        log_warn "登记册还是空的呢~"
        log_info "使用 ${CYAN}ssh-warden add${RST} 添加第一台服务器吧喵！"
        return 0
    fi

    echo -e "  ${BOLD}已登记 ${#WARDEN_SERVERS[@]} 台服务器：${RST}"
    echo ""

    local idx=0
    for entry in "${WARDEN_SERVERS[@]}"; do
        idx=$((idx + 1))

        local alias user host port key_path note
        alias=$(get_server_alias "$entry")
        user=$(get_server_user "$entry")
        host=$(get_server_host "$entry")
        port=$(get_server_port "$entry")
        key_path=$(get_server_key "$entry")
        note=$(get_server_note "$entry")

        # 快速状态检查
        local online_str
        if check_online "$host"; then
            online_str="${GREEN}● 在线${RST}"
        else
            online_str="${RED}○ 离线${RST}"
        fi

        echo -e "  ${BOLD}${idx}. ${alias}${RST}  ${online_str}"
        echo -e "     ${ICO_SRV} ${user}@${host}:${port}"
        [ -n "$note" ] && echo -e "     ${GRAY}📝 ${note}${RST}"
        echo ""
    done

    log_separator
    log_info "快捷操作："
    echo -e "     ${CYAN}ssh-warden connect <别名>${RST}   — 连接服务器"
    echo -e "     ${CYAN}ssh-warden status  <别名>${RST}   — 查看详细状态"
    echo -e "     ${CYAN}ssh-warden remove  <别名>${RST}   — 删除服务器"
    echo -e "     ${CYAN}ssh-warden exec    <别名> <命令>${RST} — 远程执行命令"
}
