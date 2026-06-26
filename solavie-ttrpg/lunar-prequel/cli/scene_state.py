"""cli/scene_state.py — v2.2 场景状态机 + 区域 + 线索"""
import json
import sys
from datetime import datetime
from pathlib import Path
from core.state import load_state, save_state, cfg, has_companion
from core.settlement import settle_quest

VALID_TRANSITIONS = {
    "BASE":    {"BASE", "MISSION"},
    "MISSION": {"EXPLORE"},
    "EXPLORE": {"BASE", "COMBAT"},
    "COMBAT":  {"EXPLORE"},
}

TRANSITION_DESC = {
    ("BASE", "MISSION"): "接任务出发",
    ("MISSION", "EXPLORE"): "到达任务区域（自动）",
    ("EXPLORE", "COMBAT"): "遇敌/开火",
    ("COMBAT", "EXPLORE"): "战斗结束",
    ("EXPLORE", "BASE"): "撤离/任务完成",
    ("BASE", "BASE"): "日常活动",
}


def cmd_scene_state(args):
    """查看当前场景状态和允许的转换"""
    state = load_state()
    ss = state["scene_state"]
    current = ss["current"]
    allowed = sorted(VALID_TRANSITIONS.get(current, set()))
    out = {
        "current": current,
        "previous": ss.get("previous"),
        "locked": ss.get("locked", False),
        "allowed_transitions": allowed,
        "descriptions": {t: TRANSITION_DESC.get((current, t), "") for t in allowed},
        "transition_narrative": ss.get("transition_narrative"),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_scene_state_set(args):
    """切换场景状态（引擎验证合法性）"""
    state = load_state()
    target = args.state.upper()
    ss = state["scene_state"]
    current = ss["current"]
    allowed = VALID_TRANSITIONS.get(current, set())

    if target not in allowed:
        print(json.dumps({
            "error": f"非法转换：{current} → {target}",
            "current": current,
            "allowed": sorted(allowed),
            "hint": f"从 {current} 只能转换到: {', '.join(sorted(allowed))}",
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    # 执行状态转换
    previous = current
    ss["current"] = target
    ss["previous"] = previous
    ss["transition_narrative"] = None

    result = {
        "from": previous,
        "to": target,
        "description": TRANSITION_DESC.get((previous, target), ""),
    }

    # ── EXPLORE → BASE 副作用 ──
    if previous == "EXPLORE" and target == "BASE":
        # 结算任务（仅当 active 是完整任务对象且有关键字段时）
        active = state["quests"].get("active")
        settlement = None
        if active and isinstance(active, dict) and "growth" in active and args.rating:
            settlement = settle_quest(state, args.rating)
            result["settlement"] = settlement

        # 清空临时数据
        area = state["area"]
        if area["current_id"]:
            area["visited"].append(area["current_id"])
        area["current_id"] = None
        area["objects_checked"] = []

        state["clues"]["discovered"] = []
        state["clues"]["analyzed"] = []

        # 重置战斗状态
        state["combat_state"] = {
            "active": False, "round": 0,
            "initiative_order": [], "current_index": 0,
            "enemies": [], "allies": [],
        }

        result["purge"] = "临时数据已清空（区域/线索/战斗状态）"
        result["hint"] = "请调用 mission-archive add 写入任务摘要喵~"

    # ── BASE → MISSION 副作用 ──
    if previous == "BASE" and target == "MISSION":
        area = state["area"]
        area["visited"] = []
        area["objects_checked"] = []
        state["clues"]["discovered"] = []
        state["clues"]["analyzed"] = []

    # ── COMBAT → EXPLORE 副作用 ──
    if previous == "COMBAT" and target == "EXPLORE":
        state["combat_state"]["active"] = False
        result["hint"] = "战斗结束——请生成过渡叙事后继续探索"

    save_state(state)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_scene_state_transition(args):
    """查看最近一次状态转换信息"""
    state = load_state()
    ss = state["scene_state"]
    out = {
        "current": ss["current"],
        "previous": ss.get("previous"),
        "transition_narrative": ss.get("transition_narrative"),
        "locked": ss.get("locked", False),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ── 区域管理 ──
_SCRIPT_DIR = Path(__file__).parent.parent

def _load_areas_config():
    """加载区域配置文件"""
    areas_path = _SCRIPT_DIR / "config" / "areas.json"
    if not areas_path.exists():
        return {}
    with open(areas_path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_area(args):
    """进入区域——输出物件/感官/行动/出口"""
    state = load_state()
    areas = _load_areas_config()

    if args.area_id not in areas:
        print(json.dumps({
            "error": f"未知区域：{args.area_id}",
            "available": list(areas.keys()),
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    area_def = areas[args.area_id]
    state["area"]["current_id"] = args.area_id
    save_state(state)

    out = {
        "area_id": args.area_id,
        "name": area_def["name"],
        "state": area_def.get("state", "EXPLORE"),
        "overview": area_def.get("overview"),
        "objects": area_def.get("objects", []),
        "sensory": area_def.get("sensory"),
        "exits": area_def.get("exits", []),
        "hazards": area_def.get("hazards", []),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_area_list(args):
    """列出当前区域可到达的相邻区域"""
    state = load_state()
    areas = _load_areas_config()

    current_id = state["area"]["current_id"]
    if not current_id or current_id not in areas:
        print(json.dumps({
            "error": "当前不在任何区域",
            "hint": "使用 area <id> 进入区域",
            "available_root_areas": [
                aid for aid, adef in areas.items()
                if adef.get("state") == "MISSION"
            ],
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    current_area = areas[current_id]
    exits = current_area.get("exits", [])
    exit_details = []
    for exit_id in exits:
        if exit_id in areas:
            ea = areas[exit_id]
            exit_details.append({
                "id": exit_id,
                "name": ea["name"],
                "state": ea.get("state", "EXPLORE"),
            })

    out = {
        "current": {"id": current_id, "name": current_area["name"]},
        "exits": exit_details,
        "visited": state["area"].get("visited", []),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ── 线索管理 ──
def _load_clues_config():
    """加载线索配置文件"""
    clues_path = _SCRIPT_DIR / "config" / "clues.json"
    if not clues_path.exists():
        return {}
    with open(clues_path, "r", encoding="utf-8") as f:
        return json.load(f)


def cmd_clue_discover(args):
    """记录发现线索（仅登记，未分析）"""
    state = load_state()
    clues_cfg = _load_clues_config()

    if args.clue_id not in clues_cfg:
        print(json.dumps({
            "error": f"未知线索：{args.clue_id}",
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    discovered = state["clues"]["discovered"]
    if args.clue_id not in discovered:
        discovered.append(args.clue_id)

    clue_def = clues_cfg[args.clue_id]
    out = {
        "clue_id": args.clue_id,
        "name": clue_def["name"],
        "importance": clue_def["importance"],
        "unlock_skill": clue_def.get("unlock_skill"),
        "unlock_dc": clue_def.get("unlock_dc"),
        "discovered": True,
        "hint": "使用 clue analyze <id> 进行技能检定后分析此线索",
    }

    save_state(state)
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_clue_analyze(args):
    """分析线索——返回深度信息"""
    state = load_state()
    clues_cfg = _load_clues_config()

    if args.clue_id not in clues_cfg:
        print(json.dumps({
            "error": f"未知线索：{args.clue_id}",
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    clue_def = clues_cfg[args.clue_id]
    analyzed = state["clues"]["analyzed"]

    if args.clue_id not in analyzed:
        analyzed.append(args.clue_id)

    out = {
        "clue_id": args.clue_id,
        "name": clue_def["name"],
        "importance": clue_def["importance"],
        "raw_facts": clue_def.get("raw_facts"),
        "analyzed_facts": clue_def.get("analyzed_facts"),
        "related_clues": clue_def.get("related_clues", []),
        "unlocks_area": clue_def.get("unlocks_area"),
    }

    save_state(state)
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_clue_list(args):
    """列出当前已发现/已分析的线索"""
    state = load_state()
    clues_cfg = _load_clues_config()
    discovered = state["clues"]["discovered"]
    analyzed = state["clues"]["analyzed"]

    out = {
        "discovered": [
            {"id": cid, "name": clues_cfg.get(cid, {}).get("name", cid)}
            for cid in discovered
        ],
        "analyzed": [
            {"id": cid, "name": clues_cfg.get(cid, {}).get("name", cid)}
            for cid in analyzed
        ],
        "pending": [
            {"id": cid, "name": clues_cfg.get(cid, {}).get("name", cid)}
            for cid in discovered if cid not in analyzed
        ],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ── 战斗状态管理 ──
