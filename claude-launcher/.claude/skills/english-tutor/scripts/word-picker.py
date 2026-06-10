#!/usr/bin/env python3
"""
🎀 Solavie 英文训练 · 词汇抽取引擎
从 6946 大纲词汇中智能选词，确保每日训练不重复已掌握词汇。

四态流转:  new → seen → practicing → mastered
选词策略:  60% new + 30% seen + 10% practicing，mastered 不重复

基础词过滤:
  约 1500 个高中及以下基础词自动标记为 mastered，永不参与 pick。
  这些词薇儿在对话中自然使用，Master 从短语用法中体会。

语法追踪:
  grammar-log 记录高频语法错误类型，每次 pick 时输出上次弱点提示。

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

# ── 语法错误类型（用于追踪） ────────────────
GRAMMAR_TAGS = {
    "sva":        "主谓一致 (Subject-Verb Agreement)",
    "plural":     "单复数 (Singular/Plural)",
    "tense":      "时态 (Tense)",
    "article":    "冠词 a/an/the (Article)",
    "prep":       "介词搭配 (Preposition)",
    "uncountable":"不可数名词 (Uncountable Noun)",
    "wordform":   "词性混淆 (Word Form: n/v/adj/adv)",
    "wordorder":  "语序 (Word Order)",
    "spelling":   "拼写 (Spelling)",
    "pronoun":    "代词一致 (Pronoun Agreement)",
}

# ── 基础词集（高中及以下水平，自动 mastered）──
# 这些词 Master 已掌握，由薇儿在对话中自然使用，
# Master 从短语搭配和用法中体会，不需要专门记忆。
BASIC_WORDS = {
    # ── 冠词 & 限定词 ──
    "a", "an", "the", "this", "that", "these", "those",
    "some", "any", "no", "every", "each", "all", "both",
    "few", "little", "many", "much", "more", "most",
    "several", "enough", "such", "other", "another",
    "own", "same", "only",

    # ── 代词 ──
    "i", "you", "he", "she", "it", "we", "they",
    "me", "him", "her", "us", "them",
    "my", "your", "his", "its", "our", "their",
    "mine", "yours", "hers", "ours", "theirs",
    "myself", "yourself", "himself", "herself", "itself",
    "ourselves", "yourselves", "themselves",
    "who", "whom", "whose", "which", "what",
    "someone", "anyone", "everyone", "no one", "nobody",
    "something", "anything", "everything", "nothing",
    "somebody", "anybody", "everybody",

    # ── 介词 ──
    "about", "above", "across", "after", "against", "along",
    "among", "around", "at", "before", "behind", "below",
    "beneath", "beside", "between", "beyond", "by", "down",
    "during", "except", "for", "from", "in", "inside",
    "into", "near", "of", "off", "on", "onto", "out",
    "outside", "over", "past", "since", "through",
    "to", "toward", "towards", "under", "until", "unto",
    "up", "upon", "with", "within", "without",

    # ── 连词 ──
    "and", "but", "or", "nor", "so", "yet", "if",
    "because", "although", "though", "unless", "while",
    "when", "where", "whether", "than", "as",

    # ── 助动词 & 情态动词 ──
    "be", "am", "is", "are", "was", "were", "been", "being",
    "have", "has", "had", "having",
    "do", "does", "did", "doing", "done",
    "can", "could", "will", "would", "shall", "should",
    "may", "might", "must", "need", "dare", "ought",

    # ── 高频副词 ──
    "not", "also", "very", "too", "just", "now", "then",
    "here", "there", "always", "never", "often", "sometimes",
    "usually", "already", "yet", "still", "again", "once",
    "ever", "quite", "rather", "almost", "hardly", "nearly",
    "really", "certainly", "perhaps", "maybe", "probably",
    "especially", "even", "only", "else", "ago", "soon",
    "today", "tomorrow", "yesterday", "tonight",
    "early", "late", "later", "finally", "first", "last",

    # ── 基础动词（中学水平） ──
    "ask", "answer", "become", "begin", "believe", "bring",
    "build", "buy", "call", "carry", "catch", "change",
    "choose", "clean", "close", "come", "cook", "cost",
    "cry", "cut", "dance", "decide", "die", "drink",
    "drive", "eat", "enjoy", "explain", "fall", "feed",
    "feel", "fight", "fill", "find", "finish", "fly",
    "follow", "forget", "get", "give", "go", "grow",
    "happen", "hate", "hear", "help", "hold", "hope",
    "hurt", "imagine", "keep", "kill", "know", "laugh",
    "learn", "leave", "let", "lie", "like", "listen",
    "live", "look", "lose", "love", "make", "mean",
    "meet", "move", "need", "open", "pay", "pick",
    "play", "prefer", "promise", "pull", "push", "put",
    "rain", "reach", "read", "remember", "rest", "return",
    "ride", "ring", "run", "say", "see", "seem", "sell",
    "send", "set", "show", "shut", "sing", "sit", "sleep",
    "smell", "smile", "speak", "spend", "stand", "start",
    "stay", "stop", "study", "swim", "take", "talk",
    "teach", "tell", "think", "throw", "touch", "travel",
    "try", "turn", "understand", "use", "visit", "wait",
    "walk", "want", "wash", "watch", "wear", "win",
    "wish", "work", "worry", "write",

    # ── 基础名词（中学水平） ──
    "age", "air", "animal", "apple", "arm", "art", "baby",
    "back", "bag", "ball", "bank", "bed", "bird", "birthday",
    "blood", "board", "boat", "body", "bone", "book", "box",
    "boy", "brain", "bread", "breakfast", "brother", "bus",
    "cake", "car", "cat", "chair", "child", "city", "class",
    "clock", "clothes", "cloud", "coat", "coffee", "color",
    "computer", "country", "cup", "dad", "dance", "daughter",
    "day", "desk", "dinner", "doctor", "dog", "door", "dream",
    "dress", "ear", "earth", "egg", "end", "eye", "face",
    "fact", "family", "farm", "father", "field", "film",
    "finger", "fire", "fish", "floor", "flower", "food",
    "foot", "friend", "front", "fruit", "game", "garden",
    "girl", "glass", "god", "grass", "ground", "group",
    "gun", "hair", "half", "hand", "hat", "head", "heart",
    "hill", "home", "horse", "hospital", "hotel", "hour",
    "house", "husband", "ice", "idea", "island", "job",
    "key", "king", "kitchen", "knee", "knife", "lake",
    "land", "leg", "letter", "life", "light", "line", "list",
    "lot", "love", "lunch", "man", "map", "meal", "meat",
    "milk", "mind", "minute", "money", "moon", "morning",
    "mother", "mountain", "mouth", "movie", "music", "name",
    "neck", "news", "night", "noise", "nose", "number",
    "nurse", "ocean", "office", "oil", "page", "pain",
    "pair", "paper", "parent", "park", "part", "party",
    "pen", "people", "person", "phone", "photo", "picture",
    "place", "plan", "plane", "plant", "plate", "police",
    "problem", "question", "rain", "reason", "restaurant",
    "rice", "river", "road", "rock", "room", "rule", "salt",
    "school", "sea", "season", "set", "shirt", "shoe",
    "shop", "side", "sister", "size", "skin", "sky", "snow",
    "son", "song", "sound", "sport", "star", "station",
    "step", "store", "story", "street", "student", "sugar",
    "summer", "sun", "table", "tea", "teacher", "team",
    "thing", "time", "toe", "tongue", "top", "town", "train",
    "tree", "trip", "trouble", "uncle", "village", "voice",
    "wall", "war", "water", "way", "weather", "week",
    "wife", "wind", "window", "winter", "woman", "wood",
    "word", "world", "yard", "year",

    # ── 基础形容词 ──
    "afraid", "angry", "bad", "beautiful", "best", "better",
    "big", "black", "blue", "bored", "boring", "brave",
    "bright", "broken", "brown", "busy", "cheap", "clean",
    "clear", "clever", "cold", "cool", "crazy", "cute",
    "dark", "dead", "dear", "deep", "different", "dirty",
    "dry", "easy", "empty", "excited", "exciting", "fair",
    "famous", "far", "fast", "fat", "favorite", "fine",
    "free", "fresh", "friendly", "full", "funny", "glad",
    "good", "gray", "great", "green", "happy", "hard",
    "healthy", "heavy", "high", "honest", "hot", "hungry",
    "ill", "important", "interesting", "kind", "large",
    "lazy", "left", "light", "long", "loud", "lovely",
    "low", "lucky", "mad", "modern", "nervous", "new",
    "nice", "old", "orange", "poor", "popular", "pretty",
    "proud", "purple", "quiet", "ready", "red", "rich",
    "right", "round", "sad", "safe", "serious", "short",
    "sick", "silly", "simple", "slow", "small", "smart",
    "soft", "special", "strange", "strong", "stupid",
    "sure", "sweet", "tall", "terrible", "thick", "thin",
    "tired", "true", "ugly", "warm", "weak", "wet", "white",
    "whole", "wide", "wild", "wise", "wonderful", "wrong",
    "yellow", "young",

    # ── 数字 & 时间 ──
    "zero", "one", "two", "three", "four", "five", "six",
    "seven", "eight", "nine", "ten", "eleven", "twelve",
    "hundred", "thousand", "million", "billion",
    "first", "second", "third", "next",
    "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday",
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november",
    "december",
    "spring", "summer", "autumn", "winter",
    "second", "minute", "hour", "day", "week", "month", "year",

    # ── 颜色 ──
    "red", "blue", "green", "yellow", "black", "white",
    "orange", "purple", "pink", "brown", "gray", "grey",

    # ── 方位 ──
    "north", "south", "east", "west", "left", "right",
    "middle", "center", "bottom", "corner",

    # ── 常见缩写 & 感叹 ──
    "hello", "hi", "please", "sorry", "thank", "thanks",
    "goodbye", "bye", "yes", "no", "ok", "okay", "oh",
    "well", "wow",
}
# ─────────────────────────────────────────


def is_basic_word(word):
    """判断一个词是否为基础词（高中及以下水平）"""
    return word.lower() in BASIC_WORDS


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
            data = json.load(f)
            # 确保 meta 中有 grammar_errors 字段
            if "grammar_errors" not in data["meta"]:
                data["meta"]["grammar_errors"] = {}
            return data
    return {
        "words": {},
        "meta": {
            "total_sessions": 0,
            "total_words_used": 0,
            "last_updated": None,
            "grammar_errors": {},
            "session_errors": [],
        }
    }


def save_tracker(tracker):
    TRACKER_JSON.parent.mkdir(parents=True, exist_ok=True)
    tracker["meta"]["last_updated"] = datetime.now(timezone.utc).isoformat()
    with open(TRACKER_JSON, "w") as f:
        json.dump(tracker, f, indent=2, ensure_ascii=False)


def sync_vocab(tracker, all_words):
    """同步词汇 md → tracker，新词自动标记为基础词或 new"""
    synced, auto_mastered = 0, 0
    for w in all_words:
        if w not in tracker["words"]:
            if is_basic_word(w):
                tracker["words"][w] = {"state": "mastered", "used": 0, "meaning": all_words[w]}
                auto_mastered += 1
            else:
                tracker["words"][w] = {"state": "new", "used": 0, "meaning": all_words[w]}
            synced += 1
    return synced, auto_mastered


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
    groups = {"new": [], "seen": [], "practicing": [], "mastered": []}
    for p in picked:
        st = tracker["words"].get(p["word"], {}).get("state", "new")
        groups[st].append(p)

    lines = []
    session = tracker["meta"]["total_sessions"]

    # 统计
    mastered_total = sum(1 for info in tracker["words"].values() if info.get("state") == "mastered")
    basic_count = sum(1 for w in tracker["words"] if is_basic_word(w))

    lines.append(f"🇬🇧  Today's Sparring Words · Session #{session}")
    lines.append("─" * 42)

    # ── 语法弱点提醒 ──
    grammar = tracker["meta"].get("grammar_errors", {})
    session_errors = tracker["meta"].get("session_errors", [])
    if session_errors:
        recent = session_errors[-3:]  # 最近 3 次 session 的错误
        tag_counts = {}
        for entry in recent:
            for tag in entry.get("tags", []):
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
        if tag_counts:
            top_tags = sorted(tag_counts.items(), key=lambda x: -x[1])[:3]
            lines.append("🎯 Focus: " + "  |  ".join(
                f"{GRAMMAR_TAGS.get(t, t)} (×{c})" for t, c in top_tags
            ))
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

        lines.append(f"{color}◇ {label} · {label_cn}  ({len(words_list)} words){ANSI_RESET}")

        max_word_len = max(len(w) for w in words_list) if words_list else 8
        cols = 4 if max_word_len > 10 else 5
        for i in range(0, len(words_list), cols):
            row_words = words_list[i:i+cols]
            colored_row = "  ".join(f"{color}{w:<{max_word_len}}{ANSI_RESET}" for w in row_words)
            lines.append(colored_row)
        lines.append("")

    lines.append("─" * 42)
    real_pool = tracker["meta"].get("total_words", len(tracker["words"])) - basic_count
    real_mastered = mastered_total - basic_count
    lines.append(f"◇ {len(picked)} words  |  Active mastered: {real_mastered}/{real_pool}"
                 f"  |  +{basic_count} basic  |  {ANSI_RESET}")

    return "\n".join(lines)


def push_blackboard(picked, tracker):
    content = build_blackboard(picked, tracker)
    BLACKBOARD_FILE.write_text(content)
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

    # 语法弱点提示
    grammar_hint = ""
    session_errors = tracker["meta"].get("session_errors", [])
    if session_errors:
        recent = session_errors[-3:]
        tag_counts = {}
        for entry in recent:
            for tag in entry.get("tags", []):
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
        if tag_counts:
            top = sorted(tag_counts.items(), key=lambda x: -x[1])[:3]
            grammar_hint = " | ".join(
                f"{GRAMMAR_TAGS.get(t, t)} (x{c})" for t, c in top
            )

    return {
        "picked": picked,
        "summary": {
            "total": len(picked),
            "new": len(groups["new"]),
            "seen": len(groups["seen"]),
            "practicing": len(groups["practicing"]),
            "mastered": len(groups.get("mastered", [])),
        },
        "grammar_focus": grammar_hint or "暂无 — 练起来就会积累喵~",
        "stats": {
            "total_words": len(tracker["words"]),
            "total_sessions": tracker["meta"]["total_sessions"],
            "total_used": tracker["meta"]["total_words_used"],
        }
    }


def cmd_init(tracker, all_words):
    synced, auto = sync_vocab(tracker, all_words)
    save_tracker(tracker)
    return {"ok": True, "synced": synced, "auto_mastered_basic": auto, "total": len(tracker["words"])}


def cmd_stats(tracker):
    by_state = {"new": 0, "seen": 0, "practicing": 0, "mastered": 0}
    basic_count = 0
    for w, info in tracker["words"].items():
        st = info.get("state", "new")
        by_state[st] = by_state.get(st, 0) + 1
        if is_basic_word(w):
            basic_count += 1

    real_pool = len(tracker["words"]) - basic_count
    real_mastered = by_state["mastered"] - basic_count

    return {
        "by_state": by_state,
        "basic_auto_mastered": basic_count,
        "active_pool": real_pool,
        "active_mastered": real_mastered,
        "grammar_errors": tracker["meta"].get("grammar_errors", {}),
        "meta": tracker["meta"],
    }


def cmd_mark(tracker, word, new_state):
    word_lower = word.lower()
    for w, info in tracker["words"].items():
        if w.lower() == word_lower:
            old_state = info.get("state", "new")
            if is_basic_word(w) and new_state != "mastered":
                return {"ok": False, "error": f"'{w}' is a basic word — cannot demote from mastered"}
            info["state"] = new_state
            save_tracker(tracker)
            return {"ok": True, "word": w, "from": old_state, "to": new_state}
    return {"ok": False, "error": f"word '{word}' not found in tracker"}


def cmd_list_words(tracker, state_filter=None):
    words = []
    for w, info in tracker["words"].items():
        st = info.get("state", "new")
        if state_filter is None or st == state_filter:
            if is_basic_word(w) and state_filter != "mastered":
                continue  # 基础词只在对 mastered 过滤时才出现
            words.append({"word": w, "meaning": info.get("meaning", ""), "state": st, "used": info.get("used", 0)})
    return sorted(words, key=lambda x: x["used"], reverse=True)


def cmd_grammar_log(tracker, tags):
    """记录一次 session 的语法错误标签"""
    if "session_errors" not in tracker["meta"]:
        tracker["meta"]["session_errors"] = []
    if "grammar_errors" not in tracker["meta"]:
        tracker["meta"]["grammar_errors"] = {}

    entry = {
        "session": tracker["meta"]["total_sessions"],
        "tags": tags,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    tracker["meta"]["session_errors"].append(entry)

    # 累计计数
    for t in tags:
        tracker["meta"]["grammar_errors"][t] = tracker["meta"]["grammar_errors"].get(t, 0) + 1

    save_tracker(tracker)

    tag_descs = [f"{t}={GRAMMAR_TAGS.get(t, t)}" for t in tags]
    return {
        "ok": True,
        "logged": tag_descs,
        "total_errors": tracker["meta"]["grammar_errors"],
        "recent_sessions": len(tracker["meta"]["session_errors"]),
    }


def cmd_grammar_summary(tracker):
    """输出语法弱点总结"""
    errors = tracker["meta"].get("grammar_errors", {})
    session_errors = tracker["meta"].get("session_errors", [])

    if not errors:
        return {"summary": "No grammar errors recorded yet. Keep sparring! myu~", "details": {}}

    sorted_errors = sorted(errors.items(), key=lambda x: -x[1])
    details = {GRAMMAR_TAGS.get(t, t): c for t, c in sorted_errors}

    top3 = sorted_errors[:3]
    focus = " | ".join(f"{GRAMMAR_TAGS.get(t, t)} (x{c})" for t, c in top3)

    return {
        "summary": f"Top weaknesses: {focus}",
        "details": details,
        "total_sessions_with_errors": len(session_errors),
    }


# ── CLI ────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: word-picker.py <command> [args...]")
        print("  init                     初始化 tracker（首次运行）")
        print("  pick [N] [--blackboard]  选词，--blackboard 推送彩色黑板到 pane 2")
        print("  stats                    查看统计")
        print("  mark <word> <state>      手动标记（new|seen|practicing|mastered）")
        print("  list [state]             列出单词（可选状态过滤，不含基础词）")
        print("  blackboard               仅推最新黑板到 pane 2（不重新选词）")
        print("  grammar-log <tag,...>    记录语法错误标签")
        print("  grammar-summary          查看语法弱点总结")
        print("  basic-count              查看基础词数量")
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
        last_session = tracker["meta"].get("total_sessions", 0)
        if last_session == 0:
            print("📭 No session history — run 'pick --blackboard' first")
            sys.exit(0)
        last_words = sorted(
            [{"word": w, "meaning": info.get("meaning", ""), "state": info.get("state", "new"),
              "used": info.get("used", 0)}
             for w, info in tracker["words"].items() if info.get("used", 0) > 0],
            key=lambda x: x["used"],
            reverse=True
        )[:PICK_LIMIT * 3]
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
    elif cmd == "grammar-log":
        if len(sys.argv) < 3:
            print("Usage: word-picker.py grammar-log tag1,tag2,...")
            print("Tags:", ", ".join(GRAMMAR_TAGS.keys()))
            sys.exit(1)
        tags = [t.strip() for t in sys.argv[2].split(",") if t.strip()]
        result = cmd_grammar_log(tracker, tags)
    elif cmd == "grammar-summary":
        result = cmd_grammar_summary(tracker)
    elif cmd == "basic-count":
        count = sum(1 for w in all_words if is_basic_word(w))
        result = {"basic_words_in_pool": count, "total_pool": len(all_words)}
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
