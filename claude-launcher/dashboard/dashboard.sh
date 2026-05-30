#!/opt/homebrew/bin/bash
# ============================================================================
# 🖥️ 小索仪表盘主渲染引擎
# 在 tmux 顶栏持续运行，显示猫娘像素动画 + 系统状态
# ============================================================================
# 依赖: tmux, chafa (推荐), jq (可选)
# 安装: brew install tmux chafa jq
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/config.sh"

# 确保 frames 目录存在
mkdir -p "$FRAME_DIR"

# ── 终端设置 ──────────────────────────────────────────────────────────
export TERM="${TERM:-xterm-256color}"

# ── 工具函数 ──────────────────────────────────────────────────────────

# 去除 ANSI 转义码（只保留可见字符用于宽度计算）
strip_ansi() {
    # 处理：颜色码 \e[...m, 光标移动 \e[...[A-Z], OSC 序列 \e]...\a 等
    sed -e 's/\x1b\[[0-9;]*[a-zA-Z]//g' \
        -e 's/\x1b\][0-9;]*[^\x1b]*\x1b\\//g' \
        -e 's/\x1b[^m]*m//g'
}

# 计算可见字符串长度
visible_len() {
    echo "$1" | strip_ansi | wc -c | tr -d ' ' | xargs
}

# 右填充到指定宽度（正确处理 ANSI 码）
pad_right() {
    local str="$1"
    local width="$2"
    local len
    len=$(visible_len "$str")
    if [ "$len" -ge "$width" ]; then
        echo -e "$str"
    else
        local padding=$((width - len))
        printf "%s%${padding}s" "$str" ""
    fi
}

# ── 配置解析 ──────────────────────────────────────────────────────────

# 从 ANIM_CONFIG 获取指定状态的指定字段值
get_config_val() {
    local state="$1"
    local key="$2"
    local config="${ANIM_CONFIG[$state]:-${ANIM_CONFIG[$DEFAULT_STATE]}}"
    # 用纯 bash 解析 key:value; 格式
    local IFS=';'
    for pair in $config; do
        local k="${pair%%:*}"
        local v="${pair#*:}"
        if [ "$k" = "$key" ]; then
            echo "$v"
            return
        fi
    done
}

# ── 状态检测 ──────────────────────────────────────────────────────────

# 检测 Claude Code 当前运行状态
# 返回值: idle | thinking | working | waiting
detect_state() {
    # 优先级1: 钩子信号文件（最准确）
    if [ -f "$STATE_SIGNAL_FILE" ]; then
        local signal
        signal=$(cat "$STATE_SIGNAL_FILE" 2>/dev/null | tr -d ' \n')
        if [ -n "$signal" ]; then
            case "$signal" in
                thinking|working|waiting|idle) echo "$signal"; return ;;
            esac
        fi
    fi

    # 优先级2: Claude session JSON 文件
    local session_file
    session_file=$(ls -t "$CLAUDE_SESSION_DIR"/*.json 2>/dev/null | head -1)
    if [ -n "$session_file" ] && [ -f "$session_file" ]; then
        local status=""
        if command -v jq &>/dev/null; then
            status=$(jq -r '.status // "idle"' "$session_file" 2>/dev/null)
        else
            status=$(grep -o '"status":"[^"]*"' "$session_file" 2>/dev/null | head -1 | cut -d'"' -f4)
        fi

        if [ "$status" = "busy" ]; then
            # 优先级3: 检查 Claude 进程 CPU 来区分 thinking/working
            local claude_pid
            claude_pid=$(pgrep -f "claude" 2>/dev/null | head -1)
            if [ -n "$claude_pid" ] && [ "$claude_pid" != "$$" ]; then
                local cpu
                cpu=$(ps -p "$claude_pid" -o %cpu= 2>/dev/null | tr -d ' ' | cut -d. -f1)
                if [ -n "$cpu" ] && [ "$cpu" -gt 30 ] 2>/dev/null; then
                    echo "thinking"
                else
                    echo "working"
                fi
            else
                echo "working"
            fi
        else
            echo "idle"
        fi
    else
        echo "$DEFAULT_STATE"
    fi
}

# 获取 Claude 进程 PID
get_claude_pid() {
    pgrep -f "claude" 2>/dev/null | head -1
}

# 获取 Claude 进程 CPU 使用率
get_claude_cpu() {
    local pid
    pid=$(get_claude_pid)
    [ -z "$pid" ] && { echo "0"; return; }
    ps -p "$pid" -o %cpu= 2>/dev/null | tr -d ' ' | cut -d. -f1
}

# ── 系统监控 ──────────────────────────────────────────────────────────

# CPU 使用率（取所有核的平均值 %）
get_cpu_usage() {
    if command -v ps &>/dev/null; then
        local total cpu_count
        total=$(ps -A -o %cpu= 2>/dev/null | awk '{s+=$1} END {printf "%.0f", s}')
        cpu_count=$(sysctl -n hw.ncpu 2>/dev/null || echo 4)
        echo $((total / cpu_count))
    else
        echo "0"
    fi
}

# 内存使用率（macOS）
get_mem_usage() {
    if command -v vm_stat &>/dev/null; then
        local page_size mem_total pages_used mem_used
        page_size=$(sysctl -n hw.pagesize 2>/dev/null || echo 16384)
        mem_total=$(sysctl -n hw.memsize 2>/dev/null || echo 8589934592)
        pages_used=$(vm_stat | awk '/Pages active/ {print $3}' | tr -d '.')
        mem_used=$((pages_used * page_size))
        echo $((mem_used * 100 / mem_total))
    else
        echo "0"
    fi
}

# 当前 git 分支
get_git_branch() {
    local cwd
    cwd=$(tmux display-message -p '#{pane_current_path}' -t "${SESSION_NAME:-claude-catgirl}:claude.1" 2>/dev/null)
    if [ -n "$cwd" ] && [ -d "$cwd/.git" ]; then
        (cd "$cwd" && git rev-parse --abbrev-ref HEAD 2>/dev/null) || echo "-"
    else
        # 从工程目录查
        (cd "$PROJECT_ROOT" && git rev-parse --abbrev-ref HEAD 2>/dev/null) || echo "-"
    fi
}

# ── UI 辅助 ───────────────────────────────────────────────────────────

# 生成进度条字符串
make_bar() {
    local val=$1
    local total=$BAR_TOTAL
    # 限制范围 0~100
    [ "$val" -lt 0 ] && val=0
    [ "$val" -gt 100 ] && val=100
    local filled=$((val * total / 100))
    local empty=$((total - filled))
    local bar=""
    for ((i=0; i<filled; i++)); do bar+="$BAR_FILL"; done
    for ((i=0; i<empty; i++)); do bar+="$BAR_EMPTY"; done
    echo "$bar"
}

# 状态 → 表情符号
state_emoji() {
    case "$1" in
        thinking) echo "🤔" ;;
        working)  echo "🔧" ;;
        waiting)  echo "⏳" ;;
        idle)     echo "💤" ;;
        *)        echo "❓" ;;
    esac
}

# 状态 → 中文文本
state_text() {
    case "$1" in
        thinking) echo "思考中..." ;;
        working)  echo "工作中..." ;;
        waiting)  echo "等待确认" ;;
        idle)     echo "待机中..." ;;
        *)        echo "未知状态" ;;
    esac
}

# ── 猫娘动画引擎 ──────────────────────────────────────────────────────

# 计算当前应该显示的帧编号
# 参数: 状态, 帧序号, 方向(forward/backward)
# 输出: 帧序号 (换行) 方向
next_frame_num() {
    local state="$1"
    local current="$2"
    local dir="$3"
    local count
    local mode
    count=$(get_config_val "$state" "frames")
    mode=$(get_config_val "$state" "mode")

    case "$mode" in
        ping-pong)
            if [ "$dir" = "forward" ]; then
                if [ "$current" -ge "$count" ]; then
                    echo "$((current - 1))"
                    echo "backward"
                else
                    echo "$((current + 1))"
                    echo "forward"
                fi
            else
                if [ "$current" -le 1 ]; then
                    echo "$((current + 1))"
                    echo "forward"
                else
                    echo "$((current - 1))"
                    echo "backward"
                fi
            fi
            ;;
        loop)
            echo "$((current % count + 1))"
            echo "forward"
            ;;
    esac
}

# 渲染单帧像素画
# 如果 PNG 帧存在则用 chafa 转换，否则输出文字 fallback
render_frame() {
    local state="$1"
    local frame_num="$2"
    local frame_file="$FRAME_DIR/$state/$(printf "%02d" "$frame_num").png"

    if [ -f "$frame_file" ] && command -v chafa &>/dev/null; then
        # 用 chafa 转为 ANSI 彩色字符画
        chafa $CHAFA_OPTS "$frame_file" 2>/dev/null && return
    fi

    # chafa 失败 → 尝试旧版 chafa 语法
    if [ -f "$frame_file" ] && command -v chafa &>/dev/null; then
        chafa -s "$CHAFA_SIZE" "$frame_file" 2>/dev/null && return
    fi

    # 最后手段：输出文字 fallback
    text_fallback "$state"
}

# 文字 fallback（当没有 PNG 帧时显示）
text_fallback() {
    local state="$1"
    case "$state" in
        idle)
            echo '    /\_/\  '
            echo '   ( ｡-｡)  '
            echo '   (  )つ  '
            echo '    U U   '
            ;;
        thinking)
            echo '    /\_/\  '
            echo '   (｡´∀｀)  '
            echo '   (  )つ~ '
            echo '    U U🔔 '
            ;;
        working)
            echo '    /\_/\  '
            echo '   (｡･ω･｡)ﾉ'
            echo '   (  )つ🎹'
            echo '    U U   '
            ;;
        waiting)
            echo '    /\_/\  '
            echo '   (｡´?｀)  '
            echo '   (  )つ  '
            echo '   ＵＵ❓ '
            ;;
    esac
}

# ── 系统状态文本 ─────────────────────────────────────────────────────

build_stats_lines() {
    local cpu="$1"
    local mem="$2"
    local state="$3"
    local branch="$4"
    local now
    now=$(date "+%H:%M:%S")

    local cpu_bar mem_bar
    cpu_bar=$(make_bar "$cpu")
    mem_bar=$(make_bar "$mem")

    local emoji
    emoji=$(state_emoji "$state")
    local text
    text=$(state_text "$state")

    local lines=()
    lines+=("CPU ${cpu_bar} ${cpu}%")
    lines+=("MEM ${mem_bar} ${mem}%")
    lines+=("${emoji} ${text}")
    lines+=("🌿 ${branch}  🕐${now}")
    printf "%s\n" "${lines[@]}"
}

# ── 仪表盘渲染 ───────────────────────────────────────────────────────

render_dashboard() {
    local state="$1"
    local frame_num="$2"

    # ── 采集数据 ──
    local cpu mem branch
    cpu=$(get_cpu_usage)
    mem=$(get_mem_usage)
    branch=$(get_git_branch)

    # ── 渲染猫娘 ──
    local catgirl
    catgirl=$(render_frame "$state" "$frame_num")

    # ── 构建状态文本 ──
    local stats
    stats=$(build_stats_lines "$cpu" "$mem" "$state" "$branch")

    # ── 分行 ──
    mapfile -t catgirl_lines <<< "$catgirl"
    mapfile -t stats_lines <<< "$stats"

    local max=${#catgirl_lines[@]}
    [ "${#stats_lines[@]}" -gt "$max" ] && max="${#stats_lines[@]}"

    # ── 移动光标到左上角（不清屏，防闪烁） ──
    tput cup 0 0 2>/dev/null || printf "\033[H"

    # ── 合并左右显示 ──
    for ((i=0; i<max; i++)); do
        local left="${catgirl_lines[$i]:-}"
        local right="${stats_lines[$i]:-}"
        local padded
        padded=$(pad_right "$left" "$LEFT_COL_WIDTH")
        # \033[K = 清除行尾残留字符
        echo -ne "${padded} │ ${right}\033[K"
        if [ $((i + 1)) -lt "$max" ]; then
            echo
        fi
    done

    # ── 清除行尾多余行（当 top pane 高度 > 内容行数时） ──
    # 最多清到 6 行，防止清理过多
    for ((i=max; i<6; i++)); do
        echo -e "\033[K"
    done
}

# ── 主循环 ───────────────────────────────────────────────────────────

main_loop() {
    local state="$DEFAULT_STATE"
    local frame_num=1
    local direction="forward"
    local consecutive_idle=0

    # 首次渲染前短暂等待，确保 tmux 已就绪
    sleep 0.5

    while true; do
        # 检测状态
        local new_state
        new_state=$(detect_state)

        # 状态切换时重置动画
        if [ "$new_state" != "$state" ]; then
            state="$new_state"
            frame_num=1
            direction="forward"
            consecutive_idle=0
        fi

        # 渲染当前帧
        render_dashboard "$state" "$frame_num"

        # 计算下一帧
        local result
        result=$(next_frame_num "$state" "$frame_num" "$direction")
        frame_num=$(echo "$result" | head -1)
        direction=$(echo "$result" | tail -1)

        # 获取播放速度
        local speed
        speed=$(get_config_val "$state" "speed")
        [ -z "$speed" ] && speed=1.0

        # 动态睡眠
        sleep "$speed"
    done
}

# ── 信号处理 ──────────────────────────────────────────────────────────

cleanup() {
    # 恢复光标
    tput cnorm 2>/dev/null || true
    clear
    echo "🐱 小索仪表盘已关闭。再见喵~"
    exit 0
}

trap cleanup EXIT INT TERM

# ── 启动 ──────────────────────────────────────────────────────────────

# 隐藏光标（防止闪烁）
tput civis 2>/dev/null || true

# 显示启动信息
clear
echo "🐱 小索仪表盘启动中..."
echo "  等待动画帧和 Claude 连接..."
echo ""
echo "  提示: 在 dashboard/frames/ 放入像素 PNG"
echo "       即可显示可爱猫娘动画喵~"
sleep 1

# 运行主循环
main_loop
