#!/usr/bin/env python3
"""
🎀 Solavie 英文训练 · 词汇抽取引擎
从 6946 大纲词汇中智能选词，确保每日训练不重复已掌握词汇。

四态流转:  new → seen → practicing → mastered
选词策略:  60% new + 30% seen + 10% practicing，mastered 不重复

黑板系统:
  pick --blackboard → 同时输出彩色词汇到 pane 2 小黑板
  颜色标记:  ▫ new=白  ◆ seen=黄  ◇ practicing=青  ◆ mastered=绿
"""

import json
import re
import random
import subprocess
import sys
import os
from datetime import datetime, timezone
from pathlib import Path

# ── 路径 ──────────────────────────────────
KNOWLEDGE_BASE = Path("/Users/clstmleng/Projects/knowledge-base")
VOCAB_MD = KNOWLEDGE_BASE / "learning/英语/词汇/考研英语二大纲词汇.md"
TRACKER_JSON = KNOWLEDGE_BASE / "learning/英语/词汇/word-tracker.json"
BLACKBOARD_FILE = Path("/tmp/vier-blackboard.txt")
BLACKBOARD_SCRIPT = Path("/Users/clstmleng/Projects/claude-launcher/dashboard/blackboard.sh")
TARGET_PANE = "claude-catgirl:0.2"
PICK_LIMIT = 25
# ─────────────────────────────────────────

STATE_ORDER = {"new": 0, "seen": 1, "practicing": 2, "mastered": 3}

# ANSI 颜色
ANSI_RESET = "\033[0m"
STATE_COLORS = {
    "new":        "\033[37m",  # 白
    "seen":       "\033[33m",  # 黄
    "practicing": "\033[36m",  # 青
    "mastered":   "\033[32m",  # 绿
}
STATE_LABELS = {
    "new":        "NEW",
    "seen":       "SEEN",
    "practicing": "PRACTICING",
    "mastered":   "MASTERED",
}
STATE_LABELS_CN = {
    "new":        "新词",
    "seen":       "已见",
    "practicing": "练习中",
    "mastered":   "已掌握",
}


def parse_vocab_md():
    """解析词汇 md，返回 {word: meaning}"""
    words = {}
    with open(VOCAB_MD) as f:
        for line in f:
            m = re.match(r'\|\s*\d+\s*\|\s*\*\*(.+?)\*\*\s*\|\s*(.+?)\s*\|', line)
            if m:
                word = m.group(1).strip()
                meaning = m.group(2).strip()
                if word and not word.startswith("—"):
                    words[word] = meaning
    return words


def load_tracker():
    if TRACKER_JSON.exists():
        with open(TRACKER_JSON) as f:
            return json.load(f)
    return {"words": {}, "meta": {"total_sessions": 0, "total_words_used": 0, "last_updated": None}}


def save_tracker(tracker):
    TRACKER_JSON.parent.mkdir(parents=True, exist_ok=True)
    tracker["meta"]["last_updated"] = datetime.now(timezone.utc).isoformat()
    with open(TRACKER_JSON, "w") as f:
        json.dump(tracker, f, indent=2, ensure_ascii=False)


def sync_vocab(tracker, all_words):
    synced = 0
    for w in all_words:
        if w not in tracker["words"]:
            tracker["words"][w] = {"state": "new", "used": 0, "meaning": all_words[w]}
            synced += 1
    return synced


def dedup_pool(existing_pool):
    base_map = {}
    for entry in sorted(existing_pool, key=lambda x: x["used"]):
        base = re.sub(r'(s|es|ed|ing|ly|tion|ment|ness|able|ible|ful|less|ous|ive|al|er|or|est)$', '',
                      entry["word"].lower())
        base = re.sub(r'(e|y|n)$', '', base)
        if len(base) < 3:
            base = entry["word"].lower()
        if base not in base_map or entry["used"] < base_map[base]["used"]:
            base_map[base] = entry
    return list(base_map.values())


def pick_words(tracker, all_words, limit=PICK_LIMIT):
    random.seed()

    by_state = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for w, info in tracker["words"].items():
        state = info.get("state", "new")
        by_state[state].append({"word": w, "meaning": info.get("meaning", ""), "used": info.get("used", 0)})

    deduped = {}
    for state, pool in by_state.items():
        deduped[state] = dedup_pool(pool) if pool else []

    want_new = int(limit * 0.60)
    want_seen = int(limit * 0.30)
    want_practicing = limit - want_new - want_seen

    can_new = min(want_new, len(deduped["new"]))
    can_seen = min(want_seen, len(deduped["seen"]))
    can_prac = min(want_practicing, len(deduped["practicing"]))

    deficit = limit - can_new - can_seen - can_prac
    if deficit > 0:
        extra_new = min(deficit, len(deduped["new"]) - can_new)
        can_new += extra_new
        deficit -= extra_new
    extra_mastered = min(deficit, len(deduped["mastered"])) if deficit > 0 else 0

    picked_new = random.sample(deduped["new"], can_new) if can_new > 0 and deduped["new"] else []
    picked_seen = random.sample(deduped["seen"], can_seen) if can_seen > 0 and deduped["seen"] else []
    picked_prac = random.sample(deduped["practicing"], can_prac) if can_prac > 0 and deduped["practicing"] else []
    picked_mastered = random.sample(deduped["mastered"], extra_mastered) if extra_mastered > 0 and deduped["mastered"] else []
    picked = picked_new + picked_seen + picked_prac + picked_mastered

    random.shuffle(picked)

    for p in picked:
        w = p["word"]
        tracker["words"].setdefault(w, {"state": "new", "used": 0, "meaning": p["meaning"]})
        tracker["words"][w]["used"] += 1
        tracker["words"][w]["meaning"] = p["meaning"]

    tracker["meta"]["total_sessions"] += 1
    tracker["meta"]["total_words_used"] += len(picked)

    return picked


def build_blackboard(picked, tracker):
    """
    生成彩色词汇黑板内容。
    颜色按单词当前 tracker 状态决定——这样 mark 后再 pick 就能看到升级效果。
    """
    # 按当前 tracker 状态分组（不是选取时的状态，而是最新状态）
    groups = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for p in picked:
        st = tracker["words"].get(p["word"], {}).get("state", "new")
        groups[st].append(p)

    lines = []
    # 标题栏
    session = tracker["meta"]["total_sessions"]
    total_used = tracker["meta"]["total_words_used"]

    # 统计 mastered 总数
    mastered_total = sum(1 for info in tracker["words"].values() if info.get("state") == "mastered")

    lines.append(f"🇬🇧  Today's Sparring Words · Session #{session}")
    lines.append("─" * 42)
    lines.append("")

    state_order = ["new", "seen", "practicing", "mastered"]
    for st in state_order:
        if not groups[st]:
            continue
        color = STATE_COLORS[st]
        label = STATE_LABELS[st]
        label_cn = STATE_LABELS_CN[st]
        words_list = [p["word"] for p in groups[st]]

        # 彩色标题行
        lines.append(f"{color}◇ {label} · {label_cn}  ({len(words_list)} words){ANSI_RESET}")

        # 词汇按列排布（每行 4-5 个，用空格对齐）
        max_word_len = max(len(w) for w in words_list) if words_list else 8
        cols = 4 if max_word_len > 10 else 5
        for i in range(0, len(words_list), cols):
            row_words = words_list[i:i+cols]
            # 每个词用颜色包裹
            colored_row = "  ".join(f"{color}{w:<{max_word_len}}{ANSI_RESET}" for w in row_words)
            lines.append(colored_row)
        lines.append("")

    lines.append("─" * 42)
    pct = f"{mastered_total}/{tracker['meta'].get('total_words', len(tracker['words']))}"
    lines.append(f"◇ Total: {len(picked)} words  |  Mastered: {pct}  |  {ANSI_RESET}")

    return "\n".join(lines)


def push_blackboard(picked, tracker):
    """生成黑板内容 → 写入文件 → 推到 pane 2"""
    content = build_blackboard(picked, tracker)
    BLACKBOARD_FILE.write_text(content)
    # 用 tmux 直接推到 pane 2
    subprocess.run(["tmux", "send-keys", "-t", TARGET_PANE, "C-c"], capture_output=True)
    subprocess.run(["tmux", "send-keys", "-t", TARGET_PANE, f"clear && cat {BLACKBOARD_FILE}", "Enter"], capture_output=True)


# ── 命令 ───────────────────────────────────

def cmd_pick(tracker, all_words, limit=PICK_LIMIT, blackboard=False):
    picked = pick_words(tracker, all_words, limit)
    save_tracker(tracker)

    if blackboard:
        push_blackboard(picked, tracker)

    groups = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for p in picked:
        st = tracker["words"].get(p["word"], {}).get("state", "new")
        groups[st].append(p)

    return {
        "picked": picked,
        "summary": {
            "total": len(picked),
            "new": len(groups["new"]),
            "seen": len(groups["seen"]),
            "practicing": len(groups["practicing"]),
            "mastered": len(groups.get("mastered", [])),
        },
        "stats": {
            "total_words": len(tracker["words"]),
            "total_sessions": tracker["meta"]["total_sessions"],
            "total_used": tracker["meta"]["total_words_used"],
        }
    }


def cmd_init(tracker, all_words):
    synced = sync_vocab(tracker, all_words)
    save_tracker(tracker)
    return {"ok": True, "synced": synced, "total": len(tracker["words"])}


def cmd_stats(tracker):
    by_state = {"new": 0, "seen": 0, "practicing": 0, "mastered": 0}
    for info in tracker["words"].values():
        st = info.get("state", "new")
        by_state[st] = by_state.get(st, 0) + 1
    return {"by_state": by_state, "meta": tracker["meta"]}


def cmd_mark(tracker, word, new_state):
    word_lower = word.lower()
    for w, info in tracker["words"].items():
        if w.lower() == word_lower:
            old_state = info.get("state", "new")
            info["state"] = new_state
            save_tracker(tracker)
            return {"ok": True, "word": w, "from": old_state, "to": new_state}
    return {"ok": False, "error": f"word '{word}' not found in tracker"}


def cmd_list_words(tracker, state_filter=None):
    words = []
    for w, info in tracker["words"].items():
        st = info.get("state", "new")
        if state_filter is None or st == state_filter:
            words.append({"word": w, "meaning": info.get("meaning", ""), "state": st, "used": info.get("used", 0)})
    return sorted(words, key=lambda x: x["used"], reverse=True)


# ── CLI ────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: word-picker.py <command> [args...]")
        print("  init                     初始化 tracker（首次运行）")
        print("  pick [N] [--blackboard]  选词（默认 25），--blackboard 推送彩色黑板到 pane 2")
        print("  stats                    查看统计")
        print("  mark <word> <state>      手动标记（new|seen|practicing|mastered）")
        print("  list [state]             列出单词（可选状态过滤）")
        print("  blackboard               仅推最新黑板内容到 pane 2（不重新选词）")
        sys.exit(1)

    cmd = sys.argv[1]
    all_words = parse_vocab_md()
    tracker = load_tracker()

    result = None
    if cmd == "init":
        result = cmd_init(tracker, all_words)
    elif cmd == "pick":
        use_blackboard = "--blackboard" in sys.argv or "-b" in sys.argv
        args = [a for a in sys.argv[2:] if a not in ("--blackboard", "-b")]
        limit = int(args[0]) if args else PICK_LIMIT
        result = cmd_pick(tracker, all_words, limit, blackboard=use_blackboard)
    elif cmd == "blackboard":
        # 仅推送最新状态的黑板（不重新选词）
        last_session = tracker["meta"].get("total_sessions", 0)
        if last_session == 0:
            print("📭 No session history — run 'pick --blackboard' first")
            sys.exit(0)
        # 读取上一次 pick 的词汇
        last_words = sorted(
            [{"word": w, "meaning": info.get("meaning", ""), "state": info.get("state", "new"),
              "used": info.get("used", 0)}
             for w, info in tracker["words"].items() if info.get("used", 0) > 0],
            key=lambda x: x["used"],
            reverse=True
        )[:PICK_LIMIT * 3]  # 取最近使用过的一批
        if not last_words:
            print("📭 No words found — run 'pick --blackboard' first")
            sys.exit(0)
        push_blackboard(last_words[:PICK_LIMIT], tracker)
        print(json.dumps({"ok": True, "blackboard": "pushed"}, indent=2))
        return
    elif cmd == "stats":
        result = cmd_stats(tracker)
    elif cmd == "mark":
        if len(sys.argv) < 4:
            print("Usage: word-picker.py mark <word> <state>")
            sys.exit(1)
        result = cmd_mark(tracker, sys.argv[2], sys.argv[3])
    elif cmd == "list":
        state = sys.argv[2] if len(sys.argv) > 2 else None
        result = cmd_list_words(tracker, state)
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
