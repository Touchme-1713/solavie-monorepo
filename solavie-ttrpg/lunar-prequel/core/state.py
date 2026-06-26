"""
core/state.py — 状态持久化引擎

战役配置加载、state.json 读写、存档迁移。
所有 CLI 命令的基础依赖。纯 stdlib，无内部模块依赖。
"""
import json
import sys
from pathlib import Path
from datetime import datetime

# core/ 在子目录，SCRIPT_DIR 指向 lunar-prequel/
SCRIPT_DIR = Path(__file__).parent.parent
_CFG = None


def load_config():
    """加载战役配置（从本目录 config.json）"""
    config_path = SCRIPT_DIR / "config.json"
    if not config_path.exists():
        print(f"❌ 战役配置不存在：{config_path}")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def cfg():
    """懒加载战役配置"""
    global _CFG
    if _CFG is None:
        _CFG = load_config()
    return _CFG


def has_companion():
    """判断当前剧本是否启用同伴系统"""
    return cfg()["companion"].get("enabled", True)


def get_state_path():
    """获取 state.json 路径（sessions/ 子目录）"""
    sessions_dir = SCRIPT_DIR / "sessions"
    return SCRIPT_DIR, sessions_dir, sessions_dir / "state.json"


def default_state():
    """返回完整默认游戏状态"""
    c = cfg()
    ch = c["character"]
    comp = c["companion"]
    return {
        "character": {
            "hp": ch["hp"], "max_hp": ch["max_hp"], "ac": ch["ac"],
            "money": ch["money"],
            "inventory": dict(ch["default_inventory"]),
            "equipment": {
                "weapons": list(ch.get("default_equipment", {}).get("weapons", [])),
                "gear": dict(ch.get("default_equipment", {}).get("gear", {})),
                "ammo_pool": dict(ch.get("default_equipment", {}).get("ammo_pool", {})),
            },
            "relationships": {k: dict(v) for k, v in ch["default_relationships"].items()},
            "skills": {},
            "stress": 0,
        },
        "solavie": {
            "coefficients": {k: v["value"] for k, v in c["coefficients"].items()},
            "loyalty": comp["loyalty"],
            "mood": comp["mood"],
            "mood_mod": comp["mood_mod"],
            "blue_fluid": 100,
        },
        "quests": {
            "active": None,
            "completed": 0,
            "intel_points": 0,
            "intel_level": 0,
            "history": [],
        },
        "narrative": {
            "chapter": "",
            "recent_events": [],
            "full_log": [],
            "turn": c["scene"]["starting_turn"],
            "focus": 0,
        },
        "front_clocks": {
            "elf_countdown": 0,
            "mspace_lockdown": 0,
            "ato_intervention": 0,
        },
        "faction_relations": {
            "sid": "tacit_asset",
            "elf": "unknown",
            "mspace": "unknown",
            "regional_security": "adversarial",
        },
        # v2.2 — 场景状态机 + 任务归档
        "scene_state": {
            "current": "BASE",
            "previous": None,
            "transition_narrative": None,
            "locked": False,
        },
        "combat_state": {
            "active": False,
            "round": 0,
            "initiative_order": [],
            "current_index": 0,
            "enemies": [],
            "allies": [],
        },
        "area": {
            "current_id": None,
            "visited": [],
            "objects_checked": [],
        },
        "clues": {
            "discovered": [],
            "analyzed": [],
        },
        "mission_archive": [],
    }


def _migrate_inventory_to_equipment(state):
    """
    v2.1 迁移：从旧扁平 inventory 中分离检定道具到 equipment。
    仅在新载入无 equipment 字段的旧存档时执行一次。
    """
    c = cfg()
    default_equip = c["character"].get("default_equipment", {})
    default_gear = default_equip.get("gear", {})

    # 初始化 equipment
    equipment = {
        "weapons": [],
        "gear": {},
        "ammo_pool": {},
    }
    state["character"]["equipment"] = equipment

    # ── solavie.equipment → character.equipment.weapons ──
    solavie_equip = state.get("solavie", {}).pop("equipment", None)
    if solavie_equip:
        for name, desc in solavie_equip.items():
            if "配枪" in name or "手枪" in name or "枪" in name:
                equipment["weapons"].append({
                    "name": name,
                    "template": "pistol",
                    "tags": ["suppressed"] if "消音" in name else [],
                    "owner": "solavie",
                    "mag_state": "full",
                    "desc": desc,
                })

    # ── inventory → gear (匹配 config 中定义的 default_gear) ──
    inventory = state["character"].get("inventory", {})
    migrated_names = set()
    for gear_name, gear_spec in default_gear.items():
        if gear_name in inventory:
            migrated_names.add(gear_name)
            desc = inventory[gear_name]
            entry = dict(gear_spec)
            entry["desc"] = desc
            if "consumable" in gear_spec:
                entry["consumable"] = dict(gear_spec["consumable"])
            equipment["gear"][gear_name] = entry
    for name in migrated_names:
        del inventory[name]

    # ── 武器迁移（M-Space手枪残件） ──
    weapon_inventory_keys = [k for k in inventory if "手枪" in k and "残件" in k]
    for name in weapon_inventory_keys:
        desc = inventory.pop(name)
        equipment["weapons"].append({
            "name": name,
            "template": "pistol",
            "tags": [],
            "owner": "tachimi",
            "status": "broken",
            "desc": desc,
        })

    # ── 弹药迁移 ──
    ammo_keys = [k for k in inventory if "弹匣" in k or "弹药" in k]
    for name in ammo_keys:
        inventory.pop(name)
        if "compact" in name.lower() or "备用" in name:
            equipment["ammo_pool"]["compact_mags"] = (
                equipment["ammo_pool"].get("compact_mags", 0) + 1
            )


def load_state():
    """加载游戏状态，兼容 v2.0/v2.1/v2.2 旧存档自动迁移"""
    _campaign_dir, sessions_dir, state_file = get_state_path()
    sessions_dir.mkdir(parents=True, exist_ok=True)
    if state_file.exists():
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        # 懒初始化 v2.0 新字段
        state.setdefault("front_clocks", {
            "elf_countdown": 0, "mspace_lockdown": 0, "ato_intervention": 0,
        })
        state.setdefault("faction_relations", {
            "sid": "tacit_asset", "elf": "unknown",
            "mspace": "unknown", "regional_security": "adversarial",
        })
        state["character"].setdefault("skills", {})
        state["character"].setdefault("stress", 0)
        state.setdefault("solavie", {}).setdefault("blue_fluid", 100)
        state["narrative"].setdefault("chapter", "")

        # v2.1 — equipment 懒初始化 + 旧 inventory 自动迁移
        if "equipment" not in state["character"]:
            _migrate_inventory_to_equipment(state)

        # v2.2 — 场景状态机 + 区域/线索/归档
        state.setdefault("scene_state", {
            "current": "BASE", "previous": None,
            "transition_narrative": None, "locked": False,
        })
        state.setdefault("combat_state", {
            "active": False, "round": 0,
            "initiative_order": [], "current_index": 0,
            "enemies": [], "allies": [],
        })
        state.setdefault("area", {
            "current_id": None, "visited": [], "objects_checked": [],
        })
        state.setdefault("clues", {
            "discovered": [], "analyzed": [],
        })
        state.setdefault("mission_archive", [])

        return state
    return default_state()


def save_state(state):
    """持久化游戏状态到 sessions/state.json"""
    _campaign_dir, sessions_dir, state_file = get_state_path()
    sessions_dir.mkdir(parents=True, exist_ok=True)
    state["_updated"] = datetime.now().isoformat()
    with open(state_file, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
