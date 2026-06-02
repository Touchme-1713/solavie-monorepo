#!/bin/bash
# ============================================================================
# 🎨 工具函数 —— 颜色、格式化、用户交互、配置读写
# ============================================================================

# ── 颜色定义 ──────────────────────────────────────────────────────────────
RST='\033[0m'
BOLD='\033[1m'
DIM='\033[2m'

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
CYAN='\033[0;36m'
GRAY='\033[90m'

# ── 项目路径 ──────────────────────────────────────────────────────────────
WARDEN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WARDEN_CONFIG="$WARDEN_DIR/warden-config.sh"

# ── 图标前缀 ──────────────────────────────────────────────────────────────
ICO_OK="${GREEN}✅${RST}"
ICO_FAIL="${RED}❌${RST}"
ICO_WARN="${YELLOW}⚠️ ${RST}"
ICO_INFO="${CYAN}ℹ️ ${RST}"
ICO_KEY="${PURPLE}🔑${RST}"
ICO_SRV="${BLUE}🖥️ ${RST}"
ICO_DONE="${GREEN}🎉${RST}"

# ============================================================================
# 📢 输出函数
# ============================================================================

log_info()   { echo -e "  ${ICO_INFO} ${CYAN}$*${RST}"; }
log_ok()     { echo -e "  ${ICO_OK} ${GREEN}$*${RST}"; }
log_fail()   { echo -e "  ${ICO_FAIL} ${RED}$*${RST}"; }
log_warn()   { echo -e "  ${ICO_WARN} ${YELLOW}$*${RST}"; }
log_raw()    { echo -e "  $*"; }
log_key()    { echo -e "  ${ICO_KEY} ${PURPLE}$*${RST}"; }
log_srv()    { echo -e "  ${ICO_SRV} ${BLUE}$*${RST}"; }
log_done()   { echo -e "  ${ICO_DONE} ${BOLD}${GREEN}$*${RST}"; }

log_title() {
    echo ""
    echo -e "  ${BOLD}${CYAN}══════════════════════════════════════${RST}"
    echo -e "  ${BOLD}${CYAN}   $*${RST}"
    echo -e "  ${BOLD}${CYAN}══════════════════════════════════════${RST}"
    echo ""
}

log_step() {
    local n="$1"; shift
    echo -e "  ${DIM}[${n}]${RST} $*"
}

log_separator() {
    echo -e "  ${GRAY}────────────────────────────────────────${RST}"
}

# ============================================================================
# ❓ 用户交互
# ============================================================================

confirm() {
    local prompt="$1" default="${2:-Y}"
    local hint
    [ "$default" = "Y" ] && hint="[Y/n]" || hint="[y/N]"
    read -r -p "  ${BOLD}${prompt}${RST} ${hint} " ans
    ans="${ans:-$default}"
    [[ "$ans" =~ ^[Yy] ]] && return 0 || return 1
}

prompt_input() {
    local prompt="$1" default="$2"
    local hint=""
    [ -n "$default" ] && hint=" (${default})"
    read -r -p "  ${BOLD}${prompt}${RST}${hint} " ans
    echo "${ans:-$default}"
}

# ============================================================================
# 📋 配置读写
# ============================================================================

load_config() {
    if [ -f "$WARDEN_CONFIG" ]; then
        # shellcheck source=../warden-config.sh
        source "$WARDEN_CONFIG"
    else
        WARDEN_SERVERS=()
    fi
}

save_config() {
    local tmpf
    tmpf=$(mktemp /tmp/warden-config.XXXXXX)

    cat > "$tmpf" <<'HEADER'
#!/bin/bash
# ============================================================================
# 📋 SSH-Warden 服务器登记册
# 由 warden 命令自动管理，也可以手动编辑喵~
# 格式: "别名|用户|主机|端口|密钥路径|备注"
# ============================================================================

WARDEN_SERVERS=(
HEADER

    for entry in "${WARDEN_SERVERS[@]}"; do
        echo "  \"${entry}\"" >> "$tmpf"
    done

    echo ")" >> "$tmpf"

    mv "$tmpf" "$WARDEN_CONFIG"
    chmod 644 "$WARDEN_CONFIG"
    log_ok "已保存到登记册喵~"
}

# ============================================================================
# 🔍 服务器查找
# ============================================================================

find_server() {
    local alias="$1"
    for entry in "${WARDEN_SERVERS[@]}"; do
        local entry_alias="${entry%%|*}"
        if [ "$entry_alias" = "$alias" ]; then
            echo "$entry"
            return 0
        fi
    done
    return 1
}

parse_server() {
    local entry="$1"
    local IFS='|'
    read -r alias user host port key_path note <<< "$entry"
    echo "$alias|$user|$host|$port|$key_path|$note"
}

get_server_alias()   { echo "$1" | awk -F'|' '{print $1}'; }
get_server_user()    { echo "$1" | awk -F'|' '{print $2}'; }
get_server_host()    { echo "$1" | awk -F'|' '{print $3}'; }
get_server_port()    { echo "$1" | awk -F'|' '{print $4}'; }
get_server_key()     { echo "$1" | awk -F'|' '{print $5}'; }
get_server_note()    { echo "$1" | awk -F'|' '{print $6}'; }

# ============================================================================
# ✅ 依赖检查
# ============================================================================

check_deps() {
    local missing=false

    if ! command -v ssh &>/dev/null; then
        log_fail "未找到 ssh 命令！"
        missing=true
    fi

    if ! command -v ssh-keygen &>/dev/null; then
        log_fail "未找到 ssh-keygen 命令！"
        missing=true
    fi

    $missing && return 1
    return 0
}

# 检查 sshpass 是否可用
has_sshpass() {
    command -v sshpass &>/dev/null
}
