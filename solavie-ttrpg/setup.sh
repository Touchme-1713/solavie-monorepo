#!/bin/bash
# solavie-ttrpg · 环境引导脚本（macOS / Linux）
#
# Windows 用户请直接敲 claude 启动——薇儿会自动检测环境喵~
# 或者用 Git Bash / WSL 跑这个脚本也行
set -e

GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${CYAN}🎀 薇儿环境检测 · solavie-ttrpg${NC}"
echo ""

# ── 1. Claude CLI ──────────────────────────────
echo -n "🔍 Claude CLI ... "
if command -v claude &>/dev/null; then
    echo -e "${GREEN}已安装${NC} ($(claude --version 2>/dev/null || echo 'OK'))"
else
    echo -e "${RED}未安装${NC}"
    echo ""
    echo "  📦 安装方法:"
    echo "     npm install -g @anthropic-ai/claude-code"
    echo "     或: brew install --cask claude-code"
    echo ""
    exit 1
fi

# ── 2. Python ──────────────────────────────────
echo -n "🔍 Python 3 ... "
if command -v python3 &>/dev/null; then
    echo -e "${GREEN}$(python3 --version)${NC}"
else
    echo -e "${RED}未安装${NC}"
    echo "  macOS: 自带 Python3，或 brew install python3"
    echo "  Windows: winget install Python.Python.3.12"
    exit 1
fi

# ── 3. API Key ─────────────────────────────────
SETTINGS_FILE="$HOME/.claude/settings.json"
API_KEY_OK=false

if [ -f "$SETTINGS_FILE" ]; then
    token=$(python3 -c "
import json,sys
try:
    s=json.load(open('$SETTINGS_FILE'))
    t=s.get('env',{}).get('ANTHROPIC_AUTH_TOKEN','')
    print(t)
except: pass
" 2>/dev/null)
    if [ -n "$token" ] && [ "$token" != "sk-placeholder" ]; then
        API_KEY_OK=true
    fi
fi

if $API_KEY_OK; then
    echo -e "🔑 API Key ... ${GREEN}已配置${NC}"
else
    echo -e "🔑 API Key ... ${YELLOW}未配置${NC}"
    echo ""
    echo "  你需要一个 Anthropic 或 DeepSeek 的 API Key 喵~"
    echo ""
    echo "  ┌───────────┬──────────────────────────────────────┐"
    echo "  │ Anthropic │ https://console.anthropic.com/keys    │"
    echo "  │ DeepSeek  │ https://platform.deepseek.com/api_keys│"
    echo "  └───────────┴──────────────────────────────────────┘"
    echo ""
    echo -n "  请输入你的 API Key (输入后不会显示): "
    read -s API_KEY
    echo ""

    if [ -z "$API_KEY" ]; then
        echo -e "${YELLOW}  ⚠ 跳过，稍后手动配置 ~/.claude/settings.json${NC}"
    else
        if [ -f "$SETTINGS_FILE" ]; then
            python3 -c "
import json
with open('$SETTINGS_FILE') as f:
    s = json.load(f)
s.setdefault('env', {})['ANTHROPIC_AUTH_TOKEN'] = '$API_KEY'
with open('$SETTINGS_FILE', 'w') as f:
    json.dump(s, f, indent=2)
print('OK')
"
        else
            python3 -c "
import json, os
s = {'env': {'ANTHROPIC_AUTH_TOKEN': '$API_KEY'}}
os.makedirs(os.path.dirname('$SETTINGS_FILE'), exist_ok=True)
with open('$SETTINGS_FILE', 'w') as f:
    json.dump(s, f, indent=2)
print('OK')
"
        fi
        echo -e "${GREEN}  ✅ API Key 已写入 ~/.claude/settings.json${NC}"
    fi
fi

# ── 4. 验证引擎 ────────────────────────────────
echo -n "🔍 ttrpg.py 引擎 ... "
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"
if python3 ttrpg.py roll d20 >/dev/null 2>&1; then
    echo -e "${GREEN}正常${NC}"
else
    echo -e "${RED}异常${NC}"
    echo "  请检查: python3 ttrpg.py roll d20"
    exit 1
fi

# ── 5. 引导完成 ─────────────────────────────────
echo ""
echo -e "${GREEN}╔════════════════════════════════╗${NC}"
echo -e "${GREEN}║  🎀 环境就绪！可以开始了喵~    ║${NC}"
echo -e "${GREEN}╚════════════════════════════════╝${NC}"
echo ""
echo "  cd $(pwd)"
echo "  claude"
echo ""
echo "  首次启动会自动进入角色创建向导 (=^･ω･^=)"
