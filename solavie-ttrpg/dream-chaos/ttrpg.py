#!/usr/bin/env python3
"""
ttrpg.py — 🌀 混沌梦境 · 掷骰引擎 v1.0

纯 CLI 工具，不调 API，不生成叙事。
只做三件事：掷骰检定 / 查概率表 / 追踪梦态。

用法：
  python ttrpg.py new                  # 生成新角色卡
  python ttrpg.py scene                # 投场景表（网文类型+五要素）
  python ttrpg.py check <属性> [dc]    # 掷 1d20+属性 vs DC
  python ttrpg.py chaos [amount]       # 查询/更新混沌值
  python ttrpg.py presence [amount]    # 查询/更新存在感
  python ttrpg.py clock [amount]       # 查询/扣减梦钟
  python ttrpg.py status               # 输出当前完整状态
  python ttrpg.py table <表名>         # 查概率表
"""

import sys
import json
import random
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
STATE_FILE = SCRIPT_DIR / "dream_state.json"


# ═══════════════════════════════════════════
#  概率表加载
# ═══════════════════════════════════════════
def load_tables():
    path = SCRIPT_DIR / "tables.json"
    if not path.exists():
        print(json.dumps({"error": f"概率表文件不存在: {path}"}, ensure_ascii=False))
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


_TABLES = None


def tables():
    global _TABLES
    if _TABLES is None:
        _TABLES = load_tables()
    return _TABLES


# ═══════════════════════════════════════════
#  骰子引擎
# ═══════════════════════════════════════════
class Dice:
    @staticmethod
    def roll(expr: str) -> dict:
        """解析骰子表达式：d20, 2d6+4, 1d8-1"""
        expr = expr.strip().lower().replace(" ", "")
        modifier = 0
        if "+" in expr:
            expr, m = expr.rsplit("+", 1)
            modifier = int(m)
        elif "-" in expr and not expr.startswith("-"):
            expr, m = expr.rsplit("-", 1)
            modifier = -int(m)

        if expr.startswith("d"):
            count = 1
            sides = int(expr[1:])
        elif "d" in expr:
            parts = expr.split("d")
            count = int(parts[0]) if parts[0] else 1
            sides = int(parts[1])
        else:
            count = 1
            sides = int(expr)

        results = [random.randint(1, sides) for _ in range(count)]
        total = sum(results) + modifier
        return {
            "expr": f"{count}d{sides}{'+' + str(modifier) if modifier > 0 else '' if modifier == 0 else str(modifier)}",
            "results": results,
            "modifier": modifier,
            "total": total,
            "nat": results[0] if count == 1 else None,  # 自然值（仅单骰时）
        }

    @staticmethod
    def d20() -> dict:
        return Dice.roll("d20")

    @staticmethod
    def d6() -> dict:
        return Dice.roll("d6")

    @staticmethod
    def d8() -> dict:
        return Dice.roll("d8")


# ═══════════════════════════════════════════
#  梦态管理（内存操作，每次梦独立）
# ═══════════════════════════════════════════
def load_state() -> dict:
    """加载当前梦态"""
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_state(state: dict):
    """保存梦态"""
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def init_state():
    """初始化空梦态"""
    return {
        "character": {
            "name": "索拉薇儿（梦中之影）",
            "identity": "不显眼的路人",
            "attributes": {
                "INSIGHT": 0,
                "WHISPER": 0,
                "NUDGE": 0,
                "ROAST": 0,
                "DRIFT": 0,
                "LUCIDITY": 0
            }
        },
        "presence": 0,
        "chaos": 0,
        "dream_clock": 0,
        "world": None,
        "scene_elements": None,
        "round": 0,
        "log": []
    }


# ═══════════════════════════════════════════
#  命令行处理器
# ═══════════════════════════════════════════
def cmd_new():
    """生成新角色卡"""
    attrs = {}
    attr_names = ["INSIGHT", "WHISPER", "NUDGE", "ROAST", "DRIFT", "LUCIDITY"]
    rolls = []

    for name in attr_names:
        r = Dice.d6()
        attrs[name] = r["total"]
        rolls.append({"attr": name, "roll": r})

    presence = Dice.roll("1d3")["total"]
    dream_clock = Dice.roll("3d6+8")["total"]

    state = init_state()
    state["character"]["attributes"] = attrs
    state["presence"] = presence
    state["dream_clock"] = dream_clock
    state["chaos"] = 0
    state["round"] = 0
    save_state(state)

    output = {
        "action": "new_character",
        "character": {
            "name": "索拉薇儿（梦中之影）",
            "identity": "不显眼的路人 — NPC可以看到她，但总觉得她'不太重要'",
            "attributes": attrs,
            "attr_rolls": rolls,
            "presence": presence,
            "dream_clock": dream_clock,
            "chaos": 0
        },
        "summary": f"👁洞察{attrs['INSIGHT']} 🗣低语{attrs['WHISPER']} 🦋干涉{attrs['NUDGE']} 😂吐槽{attrs['ROAST']} 🌊漂流{attrs['DRIFT']} 💤清醒{attrs['LUCIDITY']} | 👤存在感{presence} 🌀混沌0 ⏰梦钟{dream_clock}"
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_scene():
    """投场景表：网文类型 + 五要素"""
    t = tables()
    state = load_state()

    # 网文类型
    world_roll = Dice.d20()
    world_key = str(world_roll["total"])
    world_info = t["world_types"]["table"].get(world_key, t["world_types"]["table"]["1"])

    # 如果是混合双开（20），再投两次
    extra_worlds = []
    if world_key == "20":
        for _ in range(2):
            r = Dice.d20()
            k = str(r["total"])
            if k != "20":
                extra_worlds.append(t["world_types"]["table"].get(k, t["world_types"]["table"]["1"]))
            else:
                extra_worlds.append({"genre": "更深层的混合", "icon": "🌀", "role": "递归缝合"})

    # 场景要素
    elements = {}
    element_rolls = {}
    for elem_key in ["protagonist", "plot_stage", "villain", "cheat"]:
        elem = t["scene_elements"][elem_key]
        r = Dice.roll(elem["dice"])
        k = str(r["total"])
        elements[elem_key] = {
            "value": elem["table"].get(k, elem["table"]["1"]),
            "key": k
        }
        element_rolls[elem_key] = r

    # 离谱度
    chaos_val = state["chaos"] if state else 0
    absurdity_roll = Dice.d6()
    absurdity = absurdity_roll["total"] + (chaos_val // 20)

    # 更新状态
    if state:
        state["world"] = {
            "genre": world_info["genre"],
            "icon": world_info["icon"],
            "role": world_info["role"],
            "extra_worlds": extra_worlds if extra_worlds else None
        }
        state["scene_elements"] = elements
        state["absurdity"] = absurdity
        save_state(state)

    output = {
        "action": "generate_scene",
        "world": {
            "roll": world_roll,
            "genre": world_info["genre"],
            "icon": world_info["icon"],
            "role": world_info["role"],
            "extra_worlds": extra_worlds if extra_worlds else None
        },
        "elements": elements,
        "element_rolls": element_rolls,
        "absurdity": {
            "roll": absurdity_roll,
            "chaos_bonus": chaos_val // 20,
            "total": absurdity
        }
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_check(attr_name: str, dc: int = 12):
    """掷 1d20 + 属性 vs DC"""
    state = load_state()
    if not state:
        print(json.dumps({"error": "没有梦态，请先运行 ttrpg.py new"}, ensure_ascii=False))
        sys.exit(1)

    # 获取属性值
    attr_map = {
        "INSIGHT": "INSIGHT", "insight": "INSIGHT", "ins": "INSIGHT", "洞察": "INSIGHT", "👁": "INSIGHT",
        "WHISPER": "WHISPER", "whisper": "WHISPER", "whi": "WHISPER", "低语": "WHISPER", "🗣": "WHISPER",
        "NUDGE": "NUDGE", "nudge": "NUDGE", "nud": "NUDGE", "干涉": "NUDGE", "🦋": "NUDGE",
        "ROAST": "ROAST", "roast": "ROAST", "roa": "ROAST", "吐槽": "ROAST", "😂": "ROAST",
        "DRIFT": "DRIFT", "drift": "DRIFT", "dri": "DRIFT", "漂流": "DRIFT", "跳跃": "DRIFT", "🌊": "DRIFT",
        "LUCIDITY": "LUCIDITY", "lucidity": "LUCIDITY", "luc": "LUCIDITY", "清醒": "LUCIDITY", "💤": "LUCIDITY"
    }
    canonical = attr_map.get(attr_name)
    if not canonical:
        print(json.dumps({
            "error": f"未知属性: {attr_name}",
            "valid": ["INSIGHT/洞察", "WHISPER/低语", "NUDGE/干涉", "ROAST/吐槽", "DRIFT/漂流", "LUCIDITY/清醒"]
        }, ensure_ascii=False))
        sys.exit(1)

    attr_val = state["character"]["attributes"].get(canonical, 0)
    d20_result = Dice.d20()
    nat = d20_result["nat"]
    total = d20_result["total"] + attr_val
    success = total >= dc

    # 评级
    if nat == 1:
        grade = "critical_fail"
        grade_label = "💥 大失败！"
    elif nat == 20:
        grade = "legendary"
        grade_label = "✨ 传奇大成功！"
    elif success:
        margin = total - dc
        if margin >= 8:
            grade = "great"
            grade_label = "🌟 大成功"
        elif margin >= 4:
            grade = "success"
            grade_label = "✅ 成功"
        else:
            grade = "partial"
            grade_label = "⚡ 勉强成功"
    else:
        margin = dc - total
        if margin >= 8:
            grade = "fail"
            grade_label = "❌ 失败"
        else:
            grade = "near_miss"
            grade_label = "💨 差一点"

    # 混沌值和存在感变动
    chaos_delta = 0
    presence_delta = 0

    if nat == 1:
        chaos_delta = 5
        presence_delta = 2
    elif nat == 20:
        chaos_delta = -6
        presence_delta = -2

    # 更新状态
    state["chaos"] = max(0, min(100, state["chaos"] + chaos_delta))
    state["presence"] = max(0, min(10, state["presence"] + presence_delta))

    # DC 描述
    dc_info = tables()["dc_scale"].get(str(dc), {"label": "自定义难度", "example": ""})

    # 混沌阶梯
    chaos_tier_key = None
    for key in tables()["chaos_tiers"]:
        lo, hi = key.split("-")
        if int(lo) <= state["chaos"] <= int(hi):
            chaos_tier_key = key
            break
    chaos_tier = tables()["chaos_tiers"].get(chaos_tier_key, {"label": "未知", "effect": ""})

    save_state(state)

    output = {
        "action": "check",
        "attribute": canonical,
        "attr_value": attr_val,
        "dc": dc,
        "dc_label": dc_info["label"],
        "d20": d20_result,
        "total": total,
        "grade": grade,
        "grade_label": grade_label,
        "success": success,
        "chaos_delta": chaos_delta,
        "presence_delta": presence_delta,
        "state_after": {
            "chaos": state["chaos"],
            "chaos_tier": chaos_tier["label"],
            "presence": state["presence"],
            "dream_clock": state["dream_clock"]
        }
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_chaos(amount: str = None):
    """查询/更新混沌值"""
    state = load_state()
    if not state:
        print(json.dumps({"error": "没有梦态，请先运行 ttrpg.py new"}, ensure_ascii=False))
        sys.exit(1)

    if amount is None:
        # 查询
        chaos_tier_key = None
        for key in tables()["chaos_tiers"]:
            lo, hi = key.split("-")
            if int(lo) <= state["chaos"] <= int(hi):
                chaos_tier_key = key
                break
        chaos_tier = tables()["chaos_tiers"].get(chaos_tier_key, {"label": "未知", "effect": ""})
        output = {
            "action": "query_chaos",
            "chaos": state["chaos"],
            "tier": chaos_tier["label"],
            "effect": chaos_tier["effect"]
        }
    else:
        delta = int(amount)
        old_chaos = state["chaos"]
        state["chaos"] = max(0, min(100, state["chaos"] + delta))
        save_state(state)
        output = {
            "action": "update_chaos",
            "old": old_chaos,
            "delta": delta,
            "new": state["chaos"]
        }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_presence(amount: str = None):
    """查询/更新存在感"""
    state = load_state()
    if not state:
        print(json.dumps({"error": "没有梦态，请先运行 ttrpg.py new"}, ensure_ascii=False))
        sys.exit(1)

    if amount is None:
        p = state["presence"]
        if p <= 3:
            desc = "完全路人，NPC 几乎不主动搭话"
        elif p <= 6:
            desc = "偶尔被注意到，NPC 可能随口问一句"
        elif p <= 9:
            desc = "被当成'有点奇怪的陌生人'，可能被卷入事件"
        else:
            desc = "梦境主角团开始认真看待小索！"

        output = {
            "action": "query_presence",
            "presence": p,
            "description": desc
        }
    else:
        delta = int(amount)
        old_p = state["presence"]
        state["presence"] = max(0, min(10, state["presence"] + delta))
        save_state(state)
        output = {
            "action": "update_presence",
            "old": old_p,
            "delta": delta,
            "new": state["presence"]
        }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_clock(amount: str = None):
    """查询/扣减梦钟"""
    state = load_state()
    if not state:
        print(json.dumps({"error": "没有梦态，请先运行 ttrpg.py new"}, ensure_ascii=False))
        sys.exit(1)

    if amount is None:
        output = {
            "action": "query_clock",
            "dream_clock": state["dream_clock"],
            "round": state["round"]
        }
    else:
        delta = int(amount)  # 通常是负数
        old_clock = state["dream_clock"]
        state["dream_clock"] = max(0, state["dream_clock"] + delta)
        state["round"] += 1
        save_state(state)
        output = {
            "action": "update_clock",
            "old": old_clock,
            "delta": delta,
            "new": state["dream_clock"],
            "round": state["round"]
        }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_status():
    """输出当前完整状态快照"""
    state = load_state()
    if not state:
        print(json.dumps({"error": "没有梦态，请先运行 ttrpg.py new"}, ensure_ascii=False))
        sys.exit(1)

    # 混沌阶梯
    chaos_tier_key = None
    for key in tables()["chaos_tiers"]:
        lo, hi = key.split("-")
        if int(lo) <= state["chaos"] <= int(hi):
            chaos_tier_key = key
            break
    chaos_tier = tables()["chaos_tiers"].get(chaos_tier_key, {"label": "未知", "effect": ""})

    # 存在感描述
    p = state["presence"]
    if p <= 3:
        presence_desc = "完全路人"
    elif p <= 6:
        presence_desc = "偶尔被注意"
    elif p <= 9:
        presence_desc = "有点奇怪的陌生人"
    else:
        presence_desc = "被认真看待"

    output = {
        "action": "status",
        "character": state["character"],
        "presence": {"value": state["presence"], "description": presence_desc},
        "chaos": {"value": state["chaos"], "tier": chaos_tier["label"], "effect": chaos_tier["effect"]},
        "dream_clock": state["dream_clock"],
        "round": state["round"],
        "world": state.get("world"),
        "scene_elements": state.get("scene_elements"),
        "absurdity": state.get("absurdity"),
        "log": state.get("log", [])[-5:]  # 最近5条
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


def cmd_table(name: str):
    """查询概率表"""
    t = tables()

    # 支持的查询
    if name in ("world", "worlds", "world_types", "网文"):
        table_data = t["world_types"]["table"]
        print(json.dumps({"table": "world_types", "data": table_data}, ensure_ascii=False, indent=2))

    elif name in ("protagonist", "主角", "人设"):
        print(json.dumps({"table": "protagonist", "data": t["scene_elements"]["protagonist"]["table"]}, ensure_ascii=False, indent=2))

    elif name in ("stage", "plot_stage", "剧情", "阶段"):
        print(json.dumps({"table": "plot_stage", "data": t["scene_elements"]["plot_stage"]["table"]}, ensure_ascii=False, indent=2))

    elif name in ("villain", "反派"):
        print(json.dumps({"table": "villain", "data": t["scene_elements"]["villain"]["table"]}, ensure_ascii=False, indent=2))

    elif name in ("cheat", "金手指"):
        print(json.dumps({"table": "cheat", "data": t["scene_elements"]["cheat"]["table"]}, ensure_ascii=False, indent=2))

    elif name in ("dc", "难度"):
        print(json.dumps({"table": "dc_scale", "data": t["dc_scale"]}, ensure_ascii=False, indent=2))

    elif name in ("chaos_tiers", "混沌阶梯"):
        print(json.dumps({"table": "chaos_tiers", "data": t["chaos_tiers"]}, ensure_ascii=False, indent=2))

    else:
        print(json.dumps({
            "error": f"未知表名: {name}",
            "available": ["world/网文", "protagonist/主角", "stage/阶段", "villain/反派", "cheat/金手指", "dc/难度", "chaos_tiers/混沌阶梯"]
        }, ensure_ascii=False))
        sys.exit(1)


# ═══════════════════════════════════════════
#  主入口
# ═══════════════════════════════════════════
def main():
    if len(sys.argv) < 2:
        print("用法: python ttrpg.py <command> [args...]")
        print("命令: new | scene | check | chaos | presence | clock | status | table")
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]

    if cmd == "new":
        cmd_new()
    elif cmd == "scene":
        cmd_scene()
    elif cmd == "check":
        attr = args[0] if args else "INSIGHT"
        dc = int(args[1]) if len(args) > 1 else 12
        cmd_check(attr, dc)
    elif cmd == "chaos":
        cmd_chaos(args[0] if args else None)
    elif cmd == "presence":
        cmd_presence(args[0] if args else None)
    elif cmd == "clock":
        cmd_clock(args[0] if args else None)
    elif cmd == "status":
        cmd_status()
    elif cmd == "table":
        cmd_table(args[0] if args else "world")
    else:
        print(json.dumps({"error": f"未知命令: {cmd}", "commands": ["new", "scene", "check", "chaos", "presence", "clock", "status", "table"]}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
