#!/usr/bin/env python3
"""
🎀 Solavie 英文训练 · 词汇抽取引擎
从 6946 大纲词汇中智能选词，确保每日训练不重复已掌握词汇。

四态流转:  new → seen → practicing → mastered
选词策略:  60% new + 30% seen + 10% practicing，mastered 不重复
"""

import json
import re
import random
import sys
import os
from datetime import datetime, timezone
from pathlib import Path

# ── 路径 ──────────────────────────────────
KNOWLEDGE_BASE = Path("/Users/clstmleng/Projects/knowledge-base")
VOCAB_MD = KNOWLEDGE_BASE / "learning/英语/词汇/考研英语二大纲词汇.md"
TRACKER_JSON = KNOWLEDGE_BASE / "learning/英语/词汇/word-tracker.json"
PICK_LIMIT = 25
SEED_FILE = Path("/tmp/english-session-seed")
# ─────────────────────────────────────────

STATE_ORDER = {"new": 0, "seen": 1, "practicing": 2, "mastered": 3}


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
    """加载词汇追踪文件，不存在则创建"""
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
    """将 md 中的新词同步到 tracker（新词状态为 new）"""
    synced = 0
    for w in all_words:
        if w not in tracker["words"]:
            tracker["words"][w] = {
                "state": "new",
                "used": 0,
                "meaning": all_words[w],
            }
            synced += 1
    return synced


def dedup_pool(existing_pool):
    """去重：同一个 base 单词只保留一个"""
    base_map = {}
    for entry in sorted(existing_pool, key=lambda x: x["used"]):
        # 取核心词：去掉前后缀的最简形式
        base = re.sub(r'(s|es|ed|ing|ly|tion|ment|ness|able|ible|ful|less|ous|ive|al|er|or|est)$', '',
                      entry["word"].lower())
        base = re.sub(r'(e|y|n)$', '', base)  # 二次清洗
        if len(base) < 3:
            base = entry["word"].lower()  # 太短就不削了
        if base not in base_map or entry["used"] < base_map[base]["used"]:
            base_map[base] = entry
    return list(base_map.values())


def pick_words(tracker, all_words, limit=PICK_LIMIT):
    """核心选词逻辑"""
    random.seed()

    # 按状态分组
    by_state = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for w, info in tracker["words"].items():
        state = info.get("state", "new")
        by_state[state].append({"word": w, "meaning": info.get("meaning", ""), "used": info.get("used", 0)})

    # 去重：new 池里去掉已被 tracked 的变体
    # （sync 阶段已处理，这里只做同词根去重）
    deduped = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for state, pool in by_state.items():
        deduped[state] = dedup_pool(pool) if pool else []

    # 理想配额
    want_new = int(limit * 0.60)
    want_seen = int(limit * 0.30)
    want_practicing = limit - want_new - want_seen  # 补零头

    # 实际可拿数量
    can_new = min(want_new, len(deduped["new"]))
    can_seen = min(want_seen, len(deduped["seen"]))
    can_prac = min(want_practicing, len(deduped["practicing"]))

    # 空缺由 new 补齐 → 还不够就 mastered 兜底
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

    # 标记状态变化 & 使用计数
    for p in picked:
        w = p["word"]
        tracker["words"].setdefault(w, {"state": "new", "used": 0, "meaning": p["meaning"]})
        tracker["words"][w]["used"] += 1
        tracker["words"][w]["meaning"] = p["meaning"]

    tracker["meta"]["total_sessions"] += 1
    tracker["meta"]["total_words_used"] += len(picked)

    return picked


def cmd_pick(tracker, all_words, limit=PICK_LIMIT):
    """pick 命令: 选词 + 保存 tracker + 输出 JSON"""
    picked = pick_words(tracker, all_words, limit)
    save_tracker(tracker)

    # 按选中顺序输出分组信息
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
    """初始化 tracker（首次运行）"""
    synced = sync_vocab(tracker, all_words)
    save_tracker(tracker)
    return {"ok": True, "synced": synced, "total": len(tracker["words"])}


def cmd_stats(tracker):
    """查看统计"""
    by_state = {"new": 0, "seen": 0, "practicing": 0, "mastered": 0}
    for info in tracker["words"].values():
        st = info.get("state", "new")
        by_state[st] = by_state.get(st, 0) + 1
    return {"by_state": by_state, "meta": tracker["meta"]}


def cmd_mark(tracker, word, new_state):
    """手动标记单词状态"""
    word_lower = word.lower()
    for w, info in tracker["words"].items():
        if w.lower() == word_lower:
            old_state = info.get("state", "new")
            info["state"] = new_state
            save_tracker(tracker)
            return {"ok": True, "word": w, "from": old_state, "to": new_state}
    return {"ok": False, "error": f"word '{word}' not found in tracker"}


def cmd_list_words(tracker, state_filter=None):
    """列出指定状态的单词"""
    words = []
    for w, info in tracker["words"].items():
        st = info.get("state", "new")
        if state_filter is None or st == state_filter:
            words.append({"word": w, "meaning": info.get("meaning", ""), "state": st, "used": info.get("used", 0)})
    return sorted(words, key=lambda x: x["used"], reverse=True)


# ── CLI ────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: word-picker.py <command> [args...]")
        print("  init                     初始化 tracker（首次运行）")
        print("  pick [N]                 选词（默认 25），输出 JSON")
        print("  stats                    查看统计")
        print("  mark <word> <state>      手动标记（new|seen|practicing|mastered）")
        print("  list [state]             列出单词（可选状态过滤）")
        sys.exit(1)

    cmd = sys.argv[1]
    all_words = parse_vocab_md()
    tracker = load_tracker()

    result = None
    if cmd == "init":
        result = cmd_init(tracker, all_words)
    elif cmd == "pick":
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else PICK_LIMIT
        result = cmd_pick(tracker, all_words, limit)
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
