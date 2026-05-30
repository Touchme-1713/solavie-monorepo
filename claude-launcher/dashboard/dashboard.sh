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
source "$SCRIPT_DIR/layout_engine.sh"

# 确保 frames 目录存在
mkdir -p "$FRAME_DIR"

# ── 终端设置 ──────────────────────────────────────────────────────────
export TERM="${TERM:-xterm-256color}"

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

render_widget_cpu() {
    local cpu=$1
    local bar
    bar=$(make_bar "$cpu")
    echo "CPU ${bar} ${cpu}%"
}

render_widget_mem() {
    local mem=$1
    local bar
    bar=$(make_bar "$mem")
    echo "MEM ${bar} ${mem}%"
}

render_widget_state() {
    local state=$1
    local emoji text
    emoji=$(state_emoji "$state")
    text=$(state_text "$state")
    echo "STA ${emoji} ${text}"
}

render_widget_gitclock() {
    local branch=$1
    local now
    now=$(date "+%H:%M:%S")
    echo "GIT 🌿 ${branch}  🕐${now}"
}

build_stats_lines() {
    local cpu="$1" mem="$2" state="$3" branch="$4"
    local lines=()

    for widget in $WIDGET_ORDER; do
        case "$widget" in
            cpu)      lines+=("$(render_widget_cpu "$cpu")") ;;
            mem)      lines+=("$(render_widget_mem "$mem")") ;;
            state)    lines+=("$(render_widget_state "$state")") ;;
            gitclock) lines+=("$(render_widget_gitclock "$branch")") ;;
        esac
    done

    printf "%s\n" "${lines[@]}"
}

# ── 仪表盘渲染 ───────────────────────────────────────────────────────

render_dashboard() {
    local state="$1" frame_num="$2"

    # ── 1. 获取终端尺寸并计算分区 ──
    local term_w term_h left_w right_w space
    read -r term_w term_h <<< "$(layout_get_dims)"
    read -r left_w right_w <<< "$(layout_calc_zones "$term_w")"
    space=$(layout_check_space "$term_h" 4)

    # ── 2. 构建统一输出缓冲区（一次性输出，消除逐行渲染的闪烁） ──
    local buffer
    buffer=$'\033[H'

    # ── 3. 空间严重不足 → 单行压缩模式 ──
    if [ "$space" = "critical" ]; then
        local emoji stxt branch cpu mem
        emoji=$(state_emoji "$state")
        stxt=$(state_text "$state")
        branch=$(get_git_branch)
        cpu=$(get_cpu_usage)
        mem=$(get_mem_usage)
        buffer+=$(layout_render_compact "$emoji" "$stxt" "$branch" "$cpu" "$mem")
        buffer+=$'\033[K'
        for ((i=1; i<term_h; i++)); do
            buffer+=$'\n\033[K'
        done

    # ── 4. 空间偏紧 → 精简双栏模式 ──
    elif [ "$space" = "tight" ]; then
        local cpu mem branch catgirl stats
        cpu=$(get_cpu_usage)
        mem=$(get_mem_usage)
        branch=$(get_git_branch)
        catgirl=$(render_frame "$state" "$frame_num")
        stats=$(build_stats_lines "$cpu" "$mem" "$state" "$branch")
        buffer+=$(layout_render_tight "$catgirl" "$stats" "$left_w" "$right_w" 2)
        buffer+=$'\033[K'
        for ((i=2; i<term_h; i++)); do
            local sep_str
            sep_str=$(layout_sep_str "$i")
            buffer+=$'\n'
            buffer+="$(printf '%*s' "$left_w" '')${sep_str}"
            buffer+=$'\033[K'
        done

    # ── 5. 空间充足 → 完整双栏模式 ──
    else
        local cpu mem branch catgirl stats catgirl_lines stats_lines
        cpu=$(get_cpu_usage)
        mem=$(get_mem_usage)
        branch=$(get_git_branch)

        catgirl=$(render_frame "$state" "$frame_num")
        stats=$(build_stats_lines "$cpu" "$mem" "$state" "$branch")

        # 分行（同时截断到可用行数）
        catgirl_lines=()
        while IFS= read -r line; do catgirl_lines+=("$line"); done \
            <<< "$(echo "$catgirl" | layout_clip_lines "$term_h")"
        stats_lines=()
        while IFS= read -r line; do stats_lines+=("$line"); done \
            <<< "$(echo "$stats" | layout_clip_lines "$term_h")"

        local max=${#catgirl_lines[@]}
        [ "${#stats_lines[@]}" -gt "$max" ] && max="${#stats_lines[@]}"

        # ── 输出固定 term_h 行，每一行都画虚线分隔符贯穿上下 ──
        for ((i=0; i<term_h; i++)); do
            local sep_str
            sep_str=$(layout_sep_str "$i")
            if [ "$i" -lt "$max" ]; then
                local left="${catgirl_lines[$i]:-}"
                local right="${stats_lines[$i]:-}"
                left=$(layout_trunc_str "$left" "$left_w")
                right=$(layout_trunc_str "$right" "$right_w")
                local padded
                padded=$(pad_right "$left" "$left_w")
                buffer+="${padded}${sep_str}${right}"
            else
                # 空行也保持虚线贯穿效果
                buffer+="$(printf '%*s' "$left_w" '')${sep_str}"
            fi
            buffer+=$'\033[K'
            if [ $((i + 1)) -lt "$term_h" ]; then
                buffer+=$'\n'
            fi
        done
    fi

    # ── 6. 一次性输出到终端（tmux 整帧更新，无中间态闪烁） ──
    echo -ne "$buffer"
}

# ── 主循环 ───────────────────────────────────────────────────────────

main_loop() {
    local state="$DEFAULT_STATE"
    local frame_num=1
    local direction="forward"

    # 渲染缓存（内容无变化时跳过重绘，减少 tmux 刷新抖动）
    local prev_state=""
    local prev_frame=0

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
        fi

        # 内容有变化时才重绘（状态变/帧动）
        if [ "$state" != "$prev_state" ] || [ "$frame_num" -ne "$prev_frame" ]; then
            render_dashboard "$state" "$frame_num"
            prev_state="$state"
            prev_frame="$frame_num"
        fi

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
