#!/bin/bash
# ============================================================================
# 🔑 密钥管理 —— 生成、查看、复制 SSH 密钥对
# ============================================================================

# utils.sh 由 warden.sh 先加载，此处直接引用 WARDEN_DIR

# ── 默认密钥路径 ──────────────────────────────────────────────────────────
DEFAULT_KEY="$HOME/.ssh/id_ed25519"
DEFAULT_KEY_PUB="${DEFAULT_KEY}.pub"

# ============================================================================
# 📋 检测现有密钥
# ============================================================================

has_key() {
    [ -f "$DEFAULT_KEY" ] && [ -f "$DEFAULT_KEY_PUB" ]
}

show_key_status() {
    if has_key; then
        log_ok "检测到 SSH 密钥对："
        log_raw ""
        log_key "  私钥：${DEFAULT_KEY}"
        log_key "  公钥：${DEFAULT_KEY_PUB}"
        log_raw ""
        log_info "公钥内容："
        log_raw ""
        cat "$DEFAULT_KEY_PUB" | sed 's/^/    /'
        log_raw ""
        log_info "指纹：$(ssh-keygen -lf "$DEFAULT_KEY_PUB" 2>/dev/null | awk '{print $2}')"
    else
        log_warn "未检测到 SSH 密钥对"
    fi
}

# ============================================================================
# 🔨 生成密钥对
# ============================================================================

cmd_keygen() {
    log_title "🔑 SSH 密钥管理"

    if has_key; then
        log_ok "已存在 Ed25519 密钥对~"
        show_key_status
        log_raw ""
        if ! confirm "是否重新生成？（会覆盖现有密钥）" "N"; then
            log_info "好的，保留现有密钥喵~"
            return 0
        fi
        log_warn "即将覆盖现有密钥..."
    fi

    log_step 1 "生成 Ed25519 密钥对（更安全、更高效）..."

    # 确保 .ssh 目录存在
    mkdir -p "$HOME/.ssh"
    chmod 700 "$HOME/.ssh"

    if ssh-keygen -t ed25519 -f "$DEFAULT_KEY" -N "" -q; then
        log_ok "密钥对生成成功喵~"
        log_raw ""
        show_key_status
        log_raw ""
        log_done "🎯 提示：使用 ${CYAN}ssh-warden keycopy${RST} 将公钥复制到服务器"
    else
        log_fail "密钥生成失败！"
        return 1
    fi
}

# ============================================================================
# 📋 查看密钥
# ============================================================================

cmd_key_show() {
    log_title "🔑 SSH 密钥信息"

    if ! has_key; then
        log_warn "未检测到 SSH 密钥对"
        log_info "使用 ${CYAN}ssh-warden keygen${RST} 生成密钥对喵~"
        return 1
    fi

    show_key_status
}

# ============================================================================
# 📤 复制公钥到服务器
# ============================================================================

cmd_keycopy() {
    local alias="$1"

    log_title "📤 复制公钥到服务器"

    if ! has_key; then
        log_warn "还没有 SSH 密钥对喵！"
        if confirm "先创建密钥对？"; then
            cmd_keygen || return 1
        else
            log_fail "取消操作"
            return 1
        fi
    fi

    # 如果传了别名，从登记册找
    if [ -n "$alias" ]; then
        load_config
        local entry
        entry=$(find_server "$alias") || {
            log_fail "未找到服务器：${alias}"
            log_info "使用 ${CYAN}ssh-warden list${RST} 查看已登记的服务器"
            return 1
        }

        local user host port
        user=$(get_server_user "$entry")
        host=$(get_server_host "$entry")
        port=$(get_server_port "$entry")

        log_srv "目标服务器：${alias} (${user}@${host}:${port})"
        log_raw ""

        # 尝试 sshpass 自动化
        if has_sshpass; then
            log_info "检测到 sshpass，尝试自动复制..."
            read -r -s -p "  请输入 ${user}@${host} 的密码（留空=手动模式）: " pass
            echo ""
            if [ -n "$pass" ]; then
                if sshpass -p "$pass" ssh-copy-id -o StrictHostKeyChecking=accept-new \
                    -p "$port" "${user}@${host}" 2>/dev/null; then
                    log_ok "公钥已复制到 ${alias} 喵~"
                    return 0
                else
                    log_fail "自动复制失败，切换手动模式..."
                fi
            fi
        fi

        # 手动模式提示
        log_warn "请手动执行以下命令复制公钥喵~"
        log_raw ""
        echo -e "    ${CYAN}ssh-copy-id -p ${port} ${user}@${host}${RST}"
        log_raw ""
        log_info "然后在 ${alias} 上测试连接："
        echo -e "    ${CYAN}ssh-warden connect ${alias}${RST}"
    else
        # 没传别名 — 只显示公钥
        log_info "公钥内容如下，请自行添加到目标服务器喵~"
        log_raw ""
        cat "$DEFAULT_KEY_PUB" | sed 's/^/    /'
        log_raw ""
        log_info "添加到服务器 ${BOLD}~/.ssh/authorized_keys${RST} 即可"
    fi
}
