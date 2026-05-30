#!/opt/homebrew/bin/bash
# ============================================================================
# 📐 小索仪表盘布局引擎 (Layout Engine)
# 接口模块：提供终端尺寸检测、分区比例计算、内容裁剪功能
#
# 所有接口函数以 layout_ 前缀命名，纯数学计算，不涉及具体内容渲染。
# 使用方式: source layout_engine.sh 后直接调用
# ============================================================================
#
# ── 接口总览 ────────────────────────────────────────────────────────────────
#   layout_get_dims         获取终端窗格宽高         输出: "W H"
#   layout_calc_zones W     按比例计算左右分区宽度   输出: "LEFT RIGHT"
#   layout_check_space H N  检查空间是否充足         输出: ok|tight|critical
#   layout_trunc_str S W    按可见宽度截断字符串     输出: 截断后字符串
#   layout_clip_lines N     从管道截取前 N 行        输出: 截取的行
#   layout_render_topbar W  渲染顶部分隔栏           输出: 分隔栏字符串
# ────────────────────────────────────────────────────────────────────────────

# 分隔符宽度（3 列）
LAYOUT_SEP_WIDTH=3

# ── 虚线分隔符 ─────────────────────────────────────────────────────────
# 根据行号输出交替的虚线/空白分隔符，形成贯穿上下的虚线视觉效果喵！
# 偶数行显示" ┊ "，奇数行显示"   "
layout_sep_str() {
    if [ $(( $1 % 2 )) -eq 0 ]; then
        echo " ┊ "
    else
        echo "   "
    fi
}

# ── 工具函数 ───────────────────────────────────────────────────────────
# 这些函数被 dashboard.sh 和 layout_engine.sh 共同使用

# 去除 ANSI 转义码（只保留可见字符用于宽度计算）
strip_ansi() {
    # 处理：颜色码 \e[...m, 光标移动 \e[...[A-Z], OSC 序列 \e]...\a 等
    sed -e 's/\x1b\[[0-9;]*[a-zA-Z]//g' \
        -e 's/\x1b\][0-9;]*[^\x1b]*\x1b\\//g' \
        -e 's/\x1b[^m]*m//g'
}

# 计算可见字符串长度（用 printf 避免 echo 的换行符污染 wc -c 计数）
visible_len() {
    printf '%s' "$1" | strip_ansi | wc -c | tr -d ' ' | xargs
}

# 右填充到指定宽度（正确处理 ANSI 码）
# 保证输出精确等于 width 列可见宽度
pad_right() {
    local str="$1"
    local width="$2"
    local len
    len=$(visible_len "$str")
    if [ "$len" -ge "$width" ]; then
        printf '%s' "$str"
    else
        printf '%s%*s' "$str" "$((width - len))" ""
    fi
}

# ── 获取终端/窗格尺寸 ───────────────────────────────────────────────────────
# 用 stty 获取当前窗格尺寸，不依赖 tmux session 焦点，
# 也不依赖 tput（后者在命令替换 $(...) 的 subshell 中会返回错误值喵！）
# 输出: "WIDTH HEIGHT"（例: "181 17"）
# 注意: stty size 返回 "ROWS COLS"，这里需要转换成 "COLS ROWS"！
layout_get_dims() {
    local dims rows cols

    dims=$(stty size 2>/dev/null) || { echo "80 24"; return; }
    rows="${dims%% *}"
    cols="${dims#* }"

    # 保险检查
    [ -z "$cols" ] || [ "$cols" -lt 10 ] && cols=80
    [ -z "$rows" ] || [ "$rows" -lt 1 ] && rows=24

    echo "$cols $rows"
}

# ── 计算左右分区宽度 ────────────────────────────────────────────────────────
# 根据总宽度和配置比例计算左右两栏的字符宽度，进行边界钳制。
#
# 全局依赖（来自 config.sh's LAYOUT_* 系列变量）:
#   LAYOUT_LEFT_RATIO   - 左栏占比 (0.0~1.0)
#   LAYOUT_MIN_LEFT     - 左栏最小宽度
#   LAYOUT_MAX_LEFT     - 左栏最大宽度 (0=不限制)
#   LAYOUT_MIN_RIGHT    - 右栏最小宽度
#
# 计算公式:
#   可用宽度 = 总宽度 - 分隔符宽度(3)
#   左栏宽度 = 可用宽度 × left_ratio
#   右栏宽度 = 可用宽度 - 左栏宽度
#   然后对左右栏分别做 min/max 钳制
#
# 参数: $1 = 终端总宽度（列数）
# 输出: "LEFT_WIDTH RIGHT_WIDTH"
layout_calc_zones() {
    local total_w=$1
    local left_ratio="${LAYOUT_LEFT_RATIO:-0.18}"
    local min_left="${LAYOUT_MIN_LEFT:-20}"
    local max_left="${LAYOUT_MAX_LEFT:-0}"
    local min_right="${LAYOUT_MIN_RIGHT:-20}"

    # 扣除分隔符后的可用宽度
    local usable=$((total_w - LAYOUT_SEP_WIDTH))
    [ "$usable" -lt 2 ] && usable=2

    # 计算初始左栏宽度
    local left_w
    left_w=$(awk "BEGIN {printf \"%d\", $usable * $left_ratio}")

    # 钳制左栏
    [ "$left_w" -lt "$min_left" ] && left_w=$min_left
    [ "$max_left" -gt 0 ] && [ "$left_w" -gt "$max_left" ] && left_w=$max_left

    # 右栏 = 剩余
    local right_w=$((usable - left_w))

    # 钳制右栏
    if [ "$right_w" -lt "$min_right" ]; then
        right_w=$min_right
        left_w=$((usable - right_w))
        # 如果左栏也被压到最低线以下…那就只能牺牲了
        [ "$left_w" -lt "$min_left" ] && left_w=$min_left && right_w=$((usable - left_w))
    fi

    # 极端保护：任何栏不小于 2
    [ "$left_w" -lt 2 ] && left_w=2
    [ "$right_w" -lt 2 ] && right_w=2

    echo "$left_w $right_w"
}

# ── 检查渲染空间是否充足 ────────────────────────────────────────────────────
# 根据当前可用行数和内容所需行数判断渲染模式
#
# 参数: $1 = 可用行数（终端高度）
#       $2 = 内容所需行数
# 输出: "ok" | "tight" | "critical"
#   ok       - 空间充足，正常渲染
#   tight    - 空间偏紧，需要精简（可用行 < 需要行）
#   critical - 严重不足（可用行 < 3），只能显示单行摘要
layout_check_space() {
    local avail=$1 needed=$2

    if [ "$avail" -lt 3 ]; then
        echo "critical"
    elif [ "$avail" -lt "$needed" ]; then
        echo "tight"
    else
        echo "ok"
    fi
}

# ── 按可见宽度截断字符串 ────────────────────────────────────────────────────
# 将字符串按可见字符宽度截断（自动去除 ANSI 转义码后计算长度）
#
# 参数: $1 = 原始字符串（可能含 ANSI 码）
#       $2 = 最大可见宽度
# 输出: 截断后的纯文本字符串
layout_trunc_str() {
    local str="$1" max_w="$2"
    local vis_len

    vis_len=$(printf '%s' "$str" | strip_ansi | wc -c | tr -d ' ')
    if [ "$vis_len" -le "$max_w" ]; then
        printf '%s' "$str"
        return
    fi

    # 截断到最大宽度（去掉 ANSI 再截）
    printf '%s' "$str" | strip_ansi | cut -c1-"$max_w"
}

# ── 从管道输入中截取前 N 行 ────────────────────────────────────────────────
# 用法:  some_command | layout_clip_lines 3
# 参数: $1 = 最大行数
layout_clip_lines() {
    local max=$1 count=0
    while IFS= read -r line; do
        [ "$count" -ge "$max" ] && break
        echo "$line"
        ((count++))
    done
}

# ── 渲染顶部分隔栏 ──────────────────────────────────────────────────────────
# 在仪表盘顶部绘制一条分隔线，视觉上区分仪表盘和下方内容。
# 格式: " ┌── catgirl ──┬── status ──┐ " 风格的装饰线
#
# 参数: $1 = 左栏宽度, $2 = 右栏宽度
# 输出: 分隔栏字符串（一行）
layout_render_topbar() {
    local left_w=$1 right_w=$2
    local left_line right_line

    # 左栏上边框: "┌" + "─"×N + "┬"
    # 右栏上边框: "─"×N + "┐"
    left_line=$(printf "┌%*s┬" "$((left_w - 1))" "")
    right_line=$(printf "%*s┐" "$((right_w - 1))" "")

    # 将空格替换为 ─
    left_line="${left_line// /─}"
    right_line="${right_line// /─}"

    echo "${left_line}${right_line}"
}

# ── 渲染简略摘要行（当空间严重不足时使用） ──────────────────────────────────
# 将内容压缩到一行显示
# 参数: $1 = 状态emoji, $2 = 状态文本, $3 = git分支, $4 = CPU%, $5 = MEM%
# 输出: 单行摘要字符串
layout_render_compact() {
    local emoji="$1" state_text="$2" branch="$3" cpu="$4" mem="$5"
    echo "${emoji} ${state_text}  CPU:${cpu}% MEM:${mem}%  🌿${branch}"
}

# ── 渲染精简行（当空间偏紧时使用） ──────────────────────────────────────────
# 左栏显示两行精简 catgirl，右栏显示两行精简 stats
# 参数: $1 = catgirl 渲染文本（多行）, $2 = stats 文本（多行）
#       $3 = 左栏宽度, $4 = 右栏宽度, $5 = 最大展示行数
layout_render_tight() {
    local catgirl="$1" stats="$2" left_w="$3" right_w="$4" max_lines="$5"
    local catgirl_lines stats_lines i

    # 分行并裁剪
    catgirl_lines=()
    while IFS= read -r line; do
        catgirl_lines+=("$line")
    done <<< "$(echo "$catgirl" | head -n "$max_lines")"

    stats_lines=()
    while IFS= read -r line; do
        stats_lines+=("$line")
    done <<< "$(echo "$stats" | head -n "$max_lines")"

    local max=${#catgirl_lines[@]}
    [ "${#stats_lines[@]}" -gt "$max" ] && max="${#stats_lines[@]}"

    for ((i=0; i<max; i++)); do
        local left="${catgirl_lines[$i]:-}"
        local right="${stats_lines[$i]:-}"
        local padded sep_str
        padded=$(pad_right "$left" "$left_w")
        sep_str=$(layout_sep_str "$i")
        echo -ne "${padded}${sep_str}${right}"
        [ $((i + 1)) -lt "$max" ] && echo
    done
}
