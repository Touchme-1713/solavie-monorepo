#!/bin/bash
# ============================================================================
# 🚪 SSH-Warden — SSH 远程服务器管家
# 用法: ssh-warden <命令> [参数...]
# ============================================================================

set -euo pipefail

# ── 解析真实路径（支持 symlink 调用） ──────────────────────────────
SCRIPT_SRC="${BASH_SOURCE[0]}"
while [ -h "$SCRIPT_SRC" ]; do
    SCRIPT_DIR="$(cd -P "$(dirname "$SCRIPT_SRC")" && pwd)"
    SCRIPT_SRC="$(readlink "$SCRIPT_SRC")"
    [[ "$SCRIPT_SRC" != /* ]] && SCRIPT_SRC="$SCRIPT_DIR/$SCRIPT_SRC"
done
SCRIPT_DIR="$(cd -P "$(dirname "$SCRIPT_SRC")" && pwd)"

# ── 加载所有模块 ──────────────────────────────────────────────────────────
source "$SCRIPT_DIR/lib/utils.sh"
source "$SCRIPT_DIR/lib/key.sh"
source "$SCRIPT_DIR/lib/connect.sh"
source "$SCRIPT_DIR/lib/core.sh"

# ============================================================================
# 📖 帮助信息
# ============================================================================

show_help() {
    echo ""
    echo -e "  ${BOLD}${CYAN}╭──────────────────────────────────────╮${RST}"
    echo -e "  ${BOLD}${CYAN}│    🔐 SSH-Warden · 远程服务器管家     │${RST}"
    echo -e "  ${BOLD}${CYAN}╰──────────────────────────────────────╯${RST}"
    echo ""
    echo -e "  ${BOLD}用法:${RST} ssh-warden ${DIM}<命令>${RST} ${GRAY}[参数...]${RST}"
    echo ""
    echo -e "  ${BOLD}📋 服务器管理${RST}"
    echo -e "    ${CYAN}add${RST}         ➕ 登记新服务器（全流程引导）"
    echo -e "    ${CYAN}remove${RST}      ❌ 删除服务器"
    echo -e "    ${CYAN}list${RST}        📋 列出所有已登记服务器"
    echo -e "    ${CYAN}status${RST}      📊 检查服务器连通状态"
    echo ""
    echo -e "  ${BOLD}🔑 密钥管理${RST}"
    echo -e "    ${CYAN}keygen${RST}      🔑 生成 Ed25519 密钥对"
    echo -e "    ${CYAN}keyshow${RST}     🔍 查看现有密钥信息"
    echo -e "    ${CYAN}keycopy${RST}     📤 复制公钥到目标服务器"
    echo ""
    echo -e "  ${BOLD}🌐 远程操作${RST}"
    echo -e "    ${CYAN}connect${RST}     🔗 SSH 连接到指定服务器"
    echo -e "    ${CYAN}exec${RST}        🖥️  在远程服务器执行命令"
    echo ""
    echo -e "  ${BOLD}📌 快速示例${RST}"
    echo -e "    ${DIM}ssh-warden add                    ${RST}  # 登记新服务器"
    echo -e "    ${DIM}ssh-warden connect 腾讯云龙虾      ${RST}  # 连接服务器"
    echo -e "    ${DIM}ssh-warden exec 腾讯云龙虾 whoami   ${RST}  # 远程执行"
    echo -e "    ${DIM}ssh-warden list                    ${RST}  # 查看全部"
    echo -e "    ${DIM}ssh-warden keygen                  ${RST}  # 生成密钥"
    echo ""
}

# ============================================================================
# 🚀 命令分发
# ============================================================================

main() {
    # 先检查依赖
    check_deps || exit 1

    case "${1:-help}" in
        # ── 服务器管理 ──
        add|a)
            cmd_add
            ;;
        remove|rm|delete|del)
            cmd_remove "${2:-}"
            ;;
        list|ls|l)
            cmd_list
            ;;
        status|st)
            cmd_status "${2:-}"
            ;;

        # ── 密钥管理 ──
        keygen|kg)
            cmd_keygen
            ;;
        keyshow|ks)
            cmd_key_show
            ;;
        keycopy|kc)
            cmd_keycopy "${2:-}"
            ;;

        # ── 远程操作 ──
        connect|c)
            cmd_connect "${2:-}"
            ;;
        exec|e)
            cmd_exec "${@:2}"
            ;;

        # ── 帮助 ──
        help|h|--help|-h)
            show_help
            ;;
        *)
            log_fail "未知命令：${1}"
            echo ""
            show_help
            exit 1
            ;;
    esac
}

main "$@"
