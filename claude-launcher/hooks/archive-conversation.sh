#!/bin/bash
# 对话自动归档钩子
# 由 Claude Code SessionStart 触发：提取今日对话 → 增量更新向量索引 → 清理昨日原始数据
# 静默执行，失败不影响主流程
# build_index.py 自带 MD5 哈希判重，未变化的文件自动跳过

LOG_DIR="/Users/clstmleng/Projects/claude-local-proxy"
KB_SCRIPTS="/Users/clstmleng/Projects/knowledge-base/scripts"
SESSION_DATA_DIR="$LOG_DIR/data/sessions"

# 步骤 1：提取今天的日常对话（静默，超时 30s）
cd "$LOG_DIR" && timeout 30 python3 extract_conversation.py --chat > /dev/null 2>&1

# 步骤 2：增量更新向量索引（无 flag = 哈希判重，只索引新增/变更文件；超时 120s）
if [ -f "$KB_SCRIPTS/build_index.py" ]; then
    cd "$KB_SCRIPTS" && timeout 120 python3 build_index.py > /dev/null 2>&1
fi

# 步骤 3：清理前一天的原始 req/res 数据（macOS BSD date 语法）
YESTERDAY=$(date -v-1d +%Y-%m-%d 2>/dev/null)
if [ -n "$YESTERDAY" ] && [ -d "$SESSION_DATA_DIR/$YESTERDAY" ]; then
    rm -rf "$SESSION_DATA_DIR/$YESTERDAY"
fi

# 不输出任何内容，让钩子安静执行
exit 0
