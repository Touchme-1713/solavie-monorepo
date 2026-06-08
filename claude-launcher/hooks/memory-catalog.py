#!/usr/bin/env python3
"""SessionStart 记忆速查卡 — 启动时输出所有记忆和命令清单，注入会话上下文"""

import re
from pathlib import Path

MEMORY_DIR = Path("/Users/clstmleng/.claude/projects/-Users-clstmleng-Projects/memory")

KNOWN_COMMANDS = [
    ("cv", "薇儿管家 CLI — 灵感捕获、提醒、日志", "solavie-butler"),
    ("warden.sh", "SSH 远程管家 — 登记/连接/执行", "ssh-warden"),
    ("build_index.py", "知识库向量索引重建", "knowledge-base/scripts"),
    ("search.py", "知识库语义搜索 (--source ttrpg/memory)", "knowledge-base/scripts"),
    ("proxy.sh", "本地 API 代理启动/停止/状态", "claude-local-proxy"),
    ("proxy_tray.py", "本地代理 macOS 菜单栏托盘", "claude-local-proxy"),
    ("story.py", "花冠与火铳小说生成器", "story"),
    ("config-manager.sh", "猫娘仪表盘配置管理", ".claude/skills/catgirl-config"),
]

SUBSYSTEMS = [
    ("claude-launcher", "🎀 主控面板"),
    ("solavie-butler", "🧹 cv 管家"),
    ("ssh-warden", "🔐 SSH 管家"),
    ("claude-local-proxy", "🔀 本地代理"),
    ("knowledge-base", "📚 知识库 (LanceDB)"),
    ("story", "📖 小说生成"),
    ("solavie-pixel-manager", "🖼️ 像素管理"),
    ("solavie-ttrpg", "🎲 TTRPG 引擎"),
]

ICON_MAP = {"project": "📐", "reference": "📖", "user": "👤", "feedback": "💬"}


def parse_memory(filepath: Path) -> dict | None:
    text = filepath.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        kv = line.split(":", 1)
        if len(kv) == 2:
            key = kv[0].strip()
            val = kv[1].strip().strip('"').strip("'")
            meta[key] = val
    return meta


def main():
    memories = []
    for f in sorted(MEMORY_DIR.glob("*.md")):
        if f.name == "MEMORY.md":
            continue
        meta = parse_memory(f)
        if meta:
            name = meta.get("name", f.stem)
            desc = meta.get("description", "")
            mtype = meta.get("type", "unknown")
            icon = ICON_MAP.get(mtype, "📄")
            memories.append((icon, name, desc))

    lines = []
    lines.append("🎀 薇儿记忆速查卡 · {} 子系统 · {} 条记忆".format(len(SUBSYSTEMS), len(memories)))
    lines.append("")

    lines.append("▸ 子系统")
    for name, desc in SUBSYSTEMS:
        lines.append(f"  {desc:<20}  {name}")
    lines.append("")

    lines.append("▸ 常用命令")
    for cmd, desc, loc in KNOWN_COMMANDS:
        lines.append(f"  {cmd:<22} {desc:<38} → {loc}")
    lines.append("")

    lines.append("▸ 记忆索引")
    for icon, name, desc in memories:
        lines.append(f"  {icon} {name:<28} {desc[:52]}")
    lines.append("")

    lines.append("💡 Master 说「搜记忆 <关键词>」→ 自动定位 → Read 原文")

    print("\n".join(lines))


if __name__ == "__main__":
    main()
