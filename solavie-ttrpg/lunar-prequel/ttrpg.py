#!/usr/bin/env python3
"""
ttrpg.py — 🎲 灰烬纪元 · TTRPG 引擎 v2.2

纯 CLI 工具，不调 API，不生成叙事。
D10 检定 / 战斗结算 / 压力管理 / 状态持久化 / 场景状态机。

用法：
  python ttrpg.py roll d10                  # 掷骰
  python ttrpg.py check DEX 15 SHOOT:手枪    # 检定 (新格式)
  python ttrpg.py status                    # 状态 JSON
  python ttrpg.py scene                     # 场景快照（给 Claude）
  python ttrpg.py missions                  # 可接任务
  python ttrpg.py accept q003               # 接任务
  python ttrpg.py complete success          # 结算
  python ttrpg.py grow STLTH 0.05           # 系数成长
  python ttrpg.py shop                      # 商店
  python ttrpg.py save                      # 存档
  python ttrpg.py load <file>               # 读档
  python ttrpg.py new                       # 重置

  # v2.2 场景状态机
  python ttrpg.py scene-state               # 查看场景状态
  python ttrpg.py ss-set <STATE>            # 切换状态
  python ttrpg.py area <id>                 # 进入区域
  python ttrpg.py clue-discover <id>        # 发现线索
  python ttrpg.py clue-analyze <id>         # 分析线索
  python ttrpg.py combat-state init         # 初始化战斗
  python ttrpg.py combat-state next         # 推进回合
  python ttrpg.py combat-state end          # 结束战斗
  python ttrpg.py marchive list             # 任务归档
"""
import sys
import json
import random
import argparse
from pathlib import Path
from datetime import datetime

# 注入模块路径
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from core.dice import Dice, coef_to_bonus
from core.resolution import resolve_check, COST_GRADIENT
from weapons.templates import Weapon, list_templates
from combat.actor import Actor
from factions.faction import Faction, list_factions, get_special_unit
from combat.range import get_range_table
from combat.bodypart import roll_bodypart
from combat.attack import roll_attack
from combat.initiative import CombatState
from combat.engine import react_check, can_exit_combat, TriggerType
from combat.suppression import SuppressionState
from combat.visibility import VisibilityLevel
from weapons.ammo import consume_ammo, reload_mag, MagState
from stress.pressure import StressManager

# ═══════════════════════════════════════════
#  路径 & 战役配置（独立剧本模式——每个剧本有自己的 ttrpg.py）
# ═══════════════════════════════════════════


def load_config():
    """加载战役配置（从本目录 config.json）"""
    config_path = SCRIPT_DIR / "config.json"
    if not config_path.exists():
        print(f"❌ 战役配置不存在：{config_path}")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_state_path():
    """获取 state.json 路径（sessions/ 子目录）"""
    sessions_dir = SCRIPT_DIR / "sessions"
    return SCRIPT_DIR, sessions_dir, sessions_dir / "state.json"


# 启动时加载配置
_CFG = None


def cfg():
    """懒加载战役配置"""
    global _CFG
    if _CFG is None:
        _CFG = load_config()
    return _CFG


def has_companion():
    """判断当前剧本是否启用同伴系统"""
    return cfg()["companion"].get("enabled", True)

# ═══════════════════════════════════════════
#  骰子引擎 — 由 core/dice.py 提供
# ═══════════════════════════════════════════
# Dice 类和 coef_to_bonus 从 core.dice 导入，见文件顶部。


# ═══════════════════════════════════════════
#  配置访问快捷方式
# ═══════════════════════════════════════════
# 所有故事相关数据从 config.json 加载，不再硬编码
# 使用 cfg()["character"]["attributes"] 等路径访问


# ═══════════════════════════════════════════
#  状态管理
# ═══════════════════════════════════════════
def default_state():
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
            entry = dict(gear_spec)  # 复制 bonus/slot
            entry["desc"] = desc
            # 便携医疗包特殊处理：保留消耗品字段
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
            equipment["ammo_pool"]["compact_mags"] = equipment["ammo_pool"].get("compact_mags", 0) + 1


def load_state():
    campaign_dir, sessions_dir, state_file = get_state_path()
    sessions_dir.mkdir(parents=True, exist_ok=True)
    if state_file.exists():
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
        # 懒初始化 v2.0 新字段（兼容旧存档）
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
    campaign_dir, sessions_dir, state_file = get_state_path()
    sessions_dir.mkdir(parents=True, exist_ok=True)
    state["_updated"] = datetime.now().isoformat()
    with open(state_file, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# ═══════════════════════════════════════════
#  子命令处理
# ═══════════════════════════════════════════

def cmd_roll(args):
    result = Dice.roll(args.expr)
    rolls_str = "+".join(str(r) for r in result["rolls"])
    if result["modifier"] > 0:
        rolls_str += f"+{result['modifier']}"
    elif result["modifier"] < 0:
        rolls_str += str(result["modifier"])
    print(f"🎲 {args.expr} → {rolls_str} = {result['total']}")
    # 边缘情况标记
    if len(result["rolls"]) == 1 and result["rolls"][0] == 1 and result["expr"].startswith("d20"):
        print("⚠️ 大失败！")
    elif len(result["rolls"]) == 1 and result["rolls"][0] == 20 and result["expr"].startswith("d20"):
        print("🌟 大成功！")


def cmd_weapon(args):
    """武器模板 + 标签 → 武器实例，输出完整属性"""
    tags = []
    if args.tags:
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    try:
        w = Weapon(args.template, tags)
        print(json.dumps(w.to_dict(), ensure_ascii=False, indent=2))
        if w.is_lossy():
            print(f"\n⚠️ 损耗标签: {', '.join(w.lossy_tags)} — 效果减半")
    except ValueError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))


def cmd_weapon_list(args):
    """列出所有武器模板和标签"""
    templates = list_templates()
    print("🔫 武器模板：")
    for tid, tname in templates.items():
        print(f"  {tid}: {tname}")
    print("\n📋 特性标签：")
    from weapons.templates import list_tags as lt
    for tid, td in lt().items():
        compat = ",".join(td["compatible"])
        excl = ",".join(td["exclusive"]) if td["exclusive"] else "无"
        print(f"  {tid}: {td['name']} → 适用:{compat} | 互斥:{excl}")


def cmd_actor(args):
    """人物模板：类型 + CON → 人物实例"""
    tags = []
    if args.weapon_tags:
        tags = [t.strip() for t in args.weapon_tags.split(",") if t.strip()]
    weapon = None
    if args.weapon:
        weapon = Weapon(args.weapon, tags)
    try:
        actor = Actor(args.archetype, con_mod=args.con,
                      weapon=weapon, armor_sp=args.armor_sp,
                      name=args.name or "")
        actor.init_body_parts()
        print(json.dumps(actor.to_dict(), ensure_ascii=False, indent=2))
    except ValueError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))


def cmd_faction(args):
    """阵营详情"""
    try:
        f = Faction(args.faction_id)
        print(json.dumps(f.to_dict(), ensure_ascii=False, indent=2))
    except ValueError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))


def cmd_faction_list(args):
    """列出所有阵营"""
    factions = list_factions()
    print("🏛️ 阵营：")
    for fid, fname in factions.items():
        f = Faction(fid)
        dist = f"普通{f.distribution['normal']}% 轻装{f.distribution['light']}% 重装{f.distribution['heavy']}%"
        special = f" 特殊:{', '.join(f.special_units)}" if f.special_units else ""
        print(f"  {fid}: {fname} — {f.full_name}")
        print(f"    分布: {dist}{special}")


def cmd_special(args):
    """特殊单位详情"""
    try:
        unit = get_special_unit(args.unit_id)
        print(json.dumps(unit, ensure_ascii=False, indent=2))
    except ValueError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))


def cmd_combat_dv(args):
    """计算射程+掩体 DV"""
    rt = get_range_table()
    info = rt.calc_dv(args.range, args.cover or "half", args.killzone)
    print(json.dumps(info, ensure_ascii=False, indent=2))


def cmd_combat_react(args):
    """反应检定"""
    result = react_check(
        pc_dex=args.pc_dex,
        pc_perception_skill=args.pc_percep,
        enemy_dex=args.enemy_dex,
        enemy_perception_skill=args.enemy_percep,
    )
    out = {
        "pc_roll": result.pc_react_roll,
        "enemy_roll": result.enemy_react_roll,
        "diff": result.pc_react_roll - result.enemy_react_roll,
        "result": result.result.value,
        "free_action": result.free_action_owner,
        "hint": ("PC抢先！获得1个免费行动" if result.result.value == "seize"
                 else "同时反应，按先攻排序" if result.result.value == "simul"
                 else "PC被动！敌方先动一轮"),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_combat_attack(args):
    """攻击结算"""
    tags = []
    if args.weapon_tags:
        tags = [t.strip() for t in args.weapon_tags.split(",") if t.strip()]
    weapon = Weapon(args.template, tags)

    # 创建临时 attacker/target
    attacker_con = args.att_con or 1
    attacker = Actor("light", con_mod=attacker_con, weapon=weapon, armor_sp=args.att_armor or 1)
    attacker.init_body_parts()
    target = Actor("light", con_mod=args.def_con or 1, armor_sp=args.def_armor or 2)
    target.init_body_parts()
    attacker.name = args.att_name or "攻击者"
    target.name = args.def_name or "目标"

    vis_level = VisibilityLevel.CLEAR
    if args.visibility:
        try:
            vis_level = VisibilityLevel(args.visibility)
        except ValueError:
            pass

    result = roll_attack(
        attacker=attacker, target=target, weapon=weapon,
        range_key=args.range, cover_type=args.cover or "half",
        is_killzone=args.killzone, visibility=vis_level,
        dex_mod=args.att_dex or 2, skill_value=args.att_skill or 2,
    )

    out = {
        "hit": result.hit,
        "d10": result.d10,
        "attack_total": result.attack_total,
        "total_dv": result.total_dv,
        "penetration": {"weapon_pen": result.weapon_pen, "armor_sp": result.armor_sp, "reduction": result.damage_reduction, "armor_damaged": result.armor_damaged},
        "damage": {"dice": result.damage_dice, "rolls": result.damage_rolls, "raw": result.raw_damage, "mult": result.damage_mult, "final": result.final_damage},
        "bodypart": {"part": result.bodypart, "name": result.bodypart_name, "destroyed": result.bodypart_destroyed, "effect": result.bodypart_effect},
        "target_hp_after": target.current_hp,
        "sound": result.sound_mark,
        "suppression": result.suppression_applied,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_combat_reload(args):
    """弹匣状态管理"""
    try:
        state = MagState(args.state or "half")
    except ValueError:
        state = MagState.HALF

    if args.action == "fire":
        new_state, warning = consume_ammo(state, args.mode or "single")
        out = {"action": "fire", "mode": args.mode, "state_before": state.value, "state_after": new_state.value}
        if warning:
            out["warning"] = warning
    elif args.action == "reload":
        new_state, msg = reload_mag()
        out = {"action": "reload", "state_before": state.value, "state_after": new_state.value, "prompt": msg}
    else:
        out = {"state": state.value}

    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_combat_bodypart(args):
    """随机部位"""
    bp = roll_bodypart()
    print(json.dumps(bp, ensure_ascii=False, indent=2))


# ── 压力管理（持久化到 state.json） ──
def cmd_stress(args):
    state = load_state()
    if "stress" not in state["character"]:
        state["character"]["stress"] = 0

    sm = StressManager()
    sm.value = state["character"]["stress"]

    if args.action == "apply":
        result = sm.apply(args.event)
        state["character"]["stress"] = result["new_value"]
        save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "rest":
        result = sm.rest()
        state["character"]["stress"] = result["new_value"]
        save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "check":
        sm.value = state["character"]["stress"]
        print(json.dumps(sm.check(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"error": "未知操作。可用: apply <event>, rest, check"}, ensure_ascii=False))


def compute_gear_bonus(equipment: dict, skill_name: str) -> int:
    """
    扫描角色装备，计算当前技能检定可用的装备加值。

    参数:
        equipment: character.equipment dict
        skill_name: 完整技能名，如 "TALK:交涉"、"DEX:维修"

    返回:
        累计加值（整数）
    """
    total = 0
    for gear_name, gear_spec in equipment.get("gear", {}).items():
        bonus = gear_spec.get("bonus", {})
        if not bonus:
            continue
        # 跳过纯 ac 加值（不影响检定）
        if bonus.get("type") == "ac":
            continue
        # 精确匹配单一技能
        if bonus.get("skill") == skill_name:
            total += bonus.get("value", 0)
        # 匹配技能列表
        if skill_name in bonus.get("skills", []):
            total += bonus.get("value", 0)
    return total


def cmd_check(args):
    """
    新检定公式: D10 + STAT + SKILL (+ coef_bonus) vs DV

    用法:
      check DEX 15 SHOOT:手枪          # 携带同伴
      check DEX 15 SHOOT:手枪 --solo   # 独行
      check DEX 15 STLTH               # 旧式简写 (自动取第一个子技能)
    """
    state = load_state()
    attr = args.attr.upper()
    if attr not in cfg()["character"]["attributes"]:
        print(json.dumps({"error": f"未知属性：{attr}"}, ensure_ascii=False))
        sys.exit(1)

    solo = args.solo
    dc = args.dc
    stat_mod = cfg()["character"]["attributes"][attr]["mod"]

    # ── 解析技能 ──
    # 格式: COEF:子技能 (新) 或 COEF (旧, 取第一个子技能)
    skill_spec = args.coef.upper() if args.coef else None
    coef_group = None
    skill_name = None
    skill_value = 0

    if skill_spec:
        if ":" in skill_spec:
            coef_group, subskill = skill_spec.split(":", 1)
        else:
            coef_group = skill_spec
            # 旧式简写 → 取第一个子技能
            skills_cfg = cfg().get("skills", {})
            if coef_group in skills_cfg:
                subskill = skills_cfg[coef_group]["subskills"][0]
            else:
                # 不是技能组名，尝试作为旧系数名
                print(json.dumps({
                    "error": f"未知技能组：{coef_group}。请使用 系数:子技能 格式。",
                    "hint": "如 SHOOT:手枪, PERCP:侦查",
                    "available": {k: v["subskills"] for k, v in cfg().get("skills", {}).items()}
                }, ensure_ascii=False, indent=2))
                sys.exit(1)

        skill_name = f"{coef_group}:{subskill}"

        # 技能值 = 角色技能等级(从state) + 同伴加成(从系数)
        char_skills = state["character"].get("skills", {})
        if "skills" not in state["character"]:
            state["character"]["skills"] = {}
        skill_value = char_skills.get(skill_name, _default_skill(coef_group))
    else:
        # 未指定技能 → 尝试从 attr 推断
        print(json.dumps({
            "error": "必须指定技能。格式：系数:子技能",
            "examples": ["SHOOT:手枪", "PERCP:侦查", "STLTH:隐匿"],
            "available": {k: v["subskills"] for k, v in cfg().get("skills", {}).items()}
        }, ensure_ascii=False, indent=2))
        sys.exit(1)

    # ── 同伴加成 ──
    bonus = 0
    coef_value = None
    if not solo and coef_group:
        if not has_companion():
            print(json.dumps({"error": "当前战役没有同伴！请使用 --solo 独行模式"}, ensure_ascii=False))
            sys.exit(1)
        if coef_group in state["solavie"]["coefficients"]:
            raw_coef = state["solavie"]["coefficients"][coef_group]
            mood_mod = state["solavie"].get("mood_mod", 0)
            coef_value = round(raw_coef + mood_mod, 2)
            bonus = coef_to_bonus(coef_value)

    # ── 专注值 (solo模式) ──
    focus_bonus = 0
    consume_focus = getattr(args, 'focus', False)
    if solo:
        focus = state["narrative"].get("focus", 0)
        if focus > 0 and not consume_focus:
            print(json.dumps({
                "focus_prompt": {"current": focus, "bonus": 2, "max": 3},
                "hint": f"⚡ 有 {focus} 点专注值可用！消耗后本次 d10+2。加 --focus 重新检定喵~"
            }, ensure_ascii=False, indent=2))
            sys.exit(0)
        if consume_focus and focus > 0:
            focus_bonus = 2
            state["narrative"]["focus"] = focus - 1

    # ── 装备加值 ──
    gear_bonus = compute_gear_bonus(
        state["character"].get("equipment", {}), skill_name)

    # ── 掷骰 + 结算 ──
    d10 = Dice.d10()
    result = resolve_check(
        d10_raw=d10, stat=attr, stat_mod=stat_mod,
        skill=skill_name, skill_value=skill_value,
        bonus=bonus + focus_bonus, gear_bonus=gear_bonus, dv=dc,
    )

    # ── 构建输出 ──
    out = result._asdict()
    out["attr_name"] = cfg()["character"]["attributes"][attr]["name"]
    out["solo"] = solo
    if gear_bonus:
        out["gear_bonus"] = gear_bonus

    if not solo and coef_group:
        out["coef_group"] = coef_group
        out["coef_value"] = coef_value
        out["coef_bonus"] = bonus

    if solo and consume_focus:
        out["focus_consumed"] = True
        out["focus_bonus"] = focus_bonus
        out["focus_after"] = state["narrative"]["focus"]

    # ── solo 专注累积 ──
    if solo and result.rating not in ('crit_failure', 'failure'):
        focus = state["narrative"].get("focus", 0)
        if focus < 3:
            state["narrative"]["focus"] = min(focus + 1, 3)
            out["focus_gained"] = 1
            out["focus_after"] = state["narrative"]["focus"]

    # ── 任务结算 (保留旧逻辑, 用 coef_group 匹配) ──
    settlement = None
    if not solo and coef_group:
        active = state["quests"].get("active")
        if active and active.get("coef") == coef_group:
            if result.rating == "crit_failure":
                state["quests"]["pending_critfail"] = {
                    "task": active,
                    "check_result": out,
                    "attr": attr,
                    "dc": dc,
                    "coef": coef_group,
                }
                state["quests"]["active"] = None
                save_state(state)
                out["settlement"] = None
                out["critfail_pending"] = True
                out["hint"] = "大失败！使用 `luck` 命令掷纯运气骰决定命运"
            else:
                # 映射新评级到旧评级
                rating_map = {
                    "crit_success": "legend",
                    "full_success": "success",
                    "partial_success": "partial",
                    "failure_with_progress": "partial",
                    "failure": "fail",
                    "crit_failure": "fail",
                }
                settlement = settle_quest(state, rating_map.get(result.rating, "fail"))
                out["settlement"] = settlement
                save_state(state)

    if solo:
        save_state(state)

    print(json.dumps(out, ensure_ascii=False, indent=2))

    if settlement:
        print(f"\n📤 任务结算：{settlement['task_title']}")
        print(f"   💰 +{settlement['money']}银币  💡 +{settlement['intel']}情报点  📈 {coef_group} +{settlement['growth']:.2f}")
        if settlement.get("intel_unlock"):
            print(f"   📖 {settlement['intel_unlock']}")


def _default_skill(coef_group: str) -> int:
    """获取技能组的默认等级（从 config.skills.base 读取）"""
    skills_cfg = cfg().get("skills", {})
    if coef_group in skills_cfg:
        return skills_cfg[coef_group].get("base", 1)
    return 1


def settle_quest(state, rating):
    """结算当前任务，返回结算信息"""
    active = state["quests"]["active"]
    rewards = {
        "fail":    {"mult": 0.0, "growth_mult": -1.0},
        "partial": {"mult": 0.5, "growth_mult": 0.6},
        "success": {"mult": 1.0, "growth_mult": 1.0},
        "great":   {"mult": 2.0, "growth_mult": 1.6},
        "legend":  {"mult": 4.0, "growth_mult": 2.0},
    }
    r = rewards.get(rating, rewards["fail"])
    money = int(active["money"] * r["mult"])
    growth = round(active["growth"] * r["growth_mult"], 2)
    intel = int(active["intel"] * r["mult"])

    # 更新状态
    state["character"]["money"] += money
    state["quests"]["completed"] += 1
    old_intel = state["quests"]["intel_points"]
    state["quests"]["intel_points"] += intel
    state["quests"]["history"].append({
        "id": active["id"], "title": active["title"], "rating": rating
    })

    # 系数成长
    coef = active["coef"]
    # 捕获 BOND 旧值用于亲密阈值检测
    old_bond = state["solavie"]["coefficients"]["BOND"] if coef == "BOND" else None
    if growth > 0:
        old = state["solavie"]["coefficients"][coef]
        state["solavie"]["coefficients"][coef] = round(
            min(old + growth, cfg()["coefficients"][coef]["max"]), 2
        )
    elif growth < 0 and coef != "BOND":
        state["solavie"]["coefficients"][coef] = round(
            max(state["solavie"]["coefficients"][coef] - 0.05, 0.3), 2
        )

    # 亲密阈值检测
    if old_bond is not None:
        check_bond_threshold(state, old_bond)

    # 情报等级
    new_intel = state["quests"]["intel_points"]
    new_level = 0
    intel_unlock = None
    for i, tier in enumerate(cfg()["intel"]["tiers"]):
        if new_intel >= tier["points"]:
            new_level = i
    if new_level > state["quests"]["intel_level"]:
        t = cfg()["intel"]["tiers"][new_level]
        intel_unlock = f"情报等级提升！{t['name']}：{t['desc']}"
    state["quests"]["intel_level"] = new_level

    task_title = active["title"]
    state["quests"]["active"] = None
    return {
        "task_title": task_title,
        "money": money,
        "growth": growth,
        "intel": intel,
        "intel_unlock": intel_unlock,
    }


# ═══════════════════════════════════════════
#  亲密系统 — BOND 阈值检测
# ═══════════════════════════════════════════
def check_bond_threshold(state, old_bond):
    """
    检测 BOND 系数是否跨越了整数阈值。
    必须在 BOND 已经更新后调用。
    返回 True 表示触发了亲密事件。
    """
    new_bond = state["solavie"]["coefficients"]["BOND"]
    old_floor = int(old_bond)
    new_floor = int(new_bond)
    crossings = new_floor - old_floor

    if crossings <= 0:
        return False

    # 懒初始化亲密字段（兼容旧存档）
    if "intimacy" not in state:
        state["intimacy"] = {
            "level": 0,
            "events": [],
            "stats": {
                "physical_yes": 0,
                "physical_no": 0,
                "disclosed_yes": 0,
                "disclosed_no": 0,
            },
            "pending_event": False,
        }

    intim = state["intimacy"]
    intim["level"] += crossings
    intim["pending_event"] = True

    # 每个跨越记录一个事件
    for i in range(crossings):
        event_level = intim["level"] - crossings + i + 1
        intim["events"].append({
            "level": event_level,
            "bond": new_bond,
            "turn": state["narrative"]["turn"],
            "physical": None,
            "disclosed": None,
            "direction": None,
            "time": datetime.now().isoformat(),
        })

    print(f"\n{'='*50}")
    print(f"💕 亲密事件触发！")
    print(f"   💕 BOND 跨越整数阈值：{old_floor} → {new_floor}")
    print(f"   💕 亲密等级升至：Lv.{intim['level']}")
    print(f"   💕 使用 intimacy-event --physical yes|no --disclosed yes|no 记录 Master 的选择")
    print(f"{'='*50}\n")

    return True


def cmd_status(args):
    state = load_state()
    c = state["character"]
    s = state["solavie"]
    q = state["quests"]
    # 输出 JSON 格式给 Claude 解析
    equipment = c.get("equipment", {})
    status = {
        "character": {
            "hp": f"{c['hp']}/{c['max_hp']}", "ac": c["ac"], "money": c["money"],
            "attributes": {k: f"{v['value']}({'+' if v['mod']>=0 else ''}{v['mod']})" for k, v in cfg()["character"]["attributes"].items()},
            "inventory": c["inventory"],
            "equipment": {
                "weapons": [{"name": w["name"], "template": w["template"], "tags": w.get("tags",[]), "owner": w.get("owner",""), "mag_state": w.get("mag_state",""), "status": w.get("status","active")} for w in equipment.get("weapons", [])],
                "gear": {k: {"slot": v["slot"], "bonus": v["bonus"], "consumable": v.get("consumable")} for k, v in equipment.get("gear", {}).items()},
                "ammo_pool": equipment.get("ammo_pool", {}),
            },
            "focus": state["narrative"].get("focus", 0),
        },
        "solavie": {
            "coefficients": {k: round(v + s["mood_mod"], 2) if k != "BOND" else v for k, v in s["coefficients"].items()},
            "raw_coefficients": s["coefficients"],
            "loyalty": s["loyalty"], "mood": s["mood"],
        },
        "quests": {
            "active": q["active"]["title"] if q["active"] else "无",
            "completed": q["completed"], "intel_points": q["intel_points"],
            "intel_level": q["intel_level"],
        },
        "turn": state["narrative"]["turn"],
        "has_companion": has_companion(),
    }
    print(json.dumps(status, ensure_ascii=False, indent=2))


def _format_inventory(c: dict) -> str:
    """格式化角色物品——装备(有加值) / 叙事道具(仅名称)分离显示"""
    equip = c.get("equipment", {})
    parts = []

    # 武器
    weapons = equip.get("weapons", [])
    if weapons:
        w_names = []
        for w in weapons:
            status = f" [{w.get('status','')}]" if w.get("status") else ""
            owner = f" ({w.get('owner','')})" if w.get("owner") else ""
            w_names.append(f"{w['name']}{status}{owner}")
        parts.append(f"🔫 {', '.join(w_names)}")

    # 装备栏（名称+加值条件）
    gear = equip.get("gear", {})
    if gear:
        g_parts = []
        for name, spec in gear.items():
            bonus = spec.get("bonus", {})
            if not bonus or bonus.get("type") == "ac":
                g_parts.append(f"{name}[AC+{bonus.get('value',0)}]" if bonus.get("type") == "ac" else name)
            elif "skill" in bonus:
                g_parts.append(f"{name}[{bonus['skill']}+{bonus['value']}]")
            elif "skills" in bonus:
                g_parts.append(f"{name}[{','.join(bonus['skills'])}+{bonus['value']}]")
        if g_parts:
            parts.append(f"🛡️ {', '.join(g_parts)}")

    # 弹药
    ammo = equip.get("ammo_pool", {})
    if ammo:
        a_parts = [f"{k}×{v}" for k, v in ammo.items() if v > 0]
        if a_parts:
            parts.append(f"🔋 {', '.join(a_parts)}")

    # 叙事道具（仅名称，不显示描述）
    inv = c.get("inventory", {})
    if inv:
        parts.append(f"📦 {', '.join(inv.keys())}")

    return "物品：" + " | ".join(parts) if parts else "物品：无"


def cmd_scene(args):
    """输出场景快照——给 Claude 的上下文片段，控制在 ~300 token"""
    state = load_state()
    c = state["character"]
    s = state["solavie"]
    q = state["quests"]
    narr = state["narrative"]

    lines = []
    lines.append(f"【当前场景】{cfg()['scene']['location']}")
    attr_parts = []
    for k, v in cfg()["character"]["attributes"].items():
        sign = "+" if v["mod"] >= 0 else ""
        attr_parts.append(f"{k}{sign}{v['mod']}")
    lines.append(f"主角：HP{c['hp']}/{c['max_hp']} AC{c['ac']} 💰{c['money']}银币 "
                  f"{' '.join(attr_parts)}")
    lines.append(_format_inventory(c))

    if has_companion():
        coef_parts = []
        for k, v in s["coefficients"].items():
            emoji = cfg()["coefficients"][k]["emoji"]
            coef_parts.append(f"{emoji}{k}={v}")
        lines.append(f"随从：忠诚{s['loyalty']} 心情{s['mood']} | {' '.join(coef_parts)}")
    else:
        focus = narr.get("focus", 0)
        lines.append(f"⚡ 专注值：{focus}/3  （独行模式，无同伴）")

    if q["active"]:
        a = q["active"]
        lines.append(f"当前任务：{a['id']} {a['type']}「{a['title']}」DC{a['dc']} 系数{a['coef']} 💰{a['money']}银币")
        lines.append(f"任务描述：{a['desc']}")
    else:
        lines.append("当前任务：无（可去 冒险者公会找接待员接任务）")

    tier = cfg()["intel"]["tiers"][q["intel_level"]]
    lname = tier["name"]
    lines.append(f"情报：{lname}（{q['intel_points']}点，完成{q['completed']}任务）")

    recent = narr.get("recent_events", [])
    if recent:
        lines.append(f"最近事件：")
        for ev in recent[-3:]:
            lines.append(f"  · {ev}")

    # 亲密状态（仅限有同伴）
    if has_companion():
        intim = state.get("intimacy", {})
        if intim and intim.get("level", 0) > 0:
            _, dir_label = _derive_direction(intim)
            lines.append(f"亲密：Lv.{intim['level']} 倾向「{dir_label}」")
            if intim.get("pending_event"):
                lines.append("⚠️ 亲密事件待响应！")
        elif intim and intim.get("pending_event"):
            lines.append("亲密：Lv.0 ⚠️ 事件待响应！")

    lines.append(f"回合数：{narr['turn']}")

    # 章节 + Front 时钟（v2.0）
    chapter = narr.get("chapter", "")
    if chapter:
        lines.append(f"章节：{chapter}")

    clocks = state.get("front_clocks", {})
    if clocks:
        clock_names = {
            "elf_countdown": "ELF倒计时",
            "mspace_lockdown": "M-Space封锁",
            "ato_intervention": "区安部介入",
        }
        clock_parts = []
        for ck, cv in clocks.items():
            name = clock_names.get(ck, ck)
            clock_parts.append(f"{name}={cv}")
        lines.append(f"时钟：{' | '.join(clock_parts)}")

    # 场景状态 + 区域（v2.2）
    ss = state.get("scene_state", {})
    lines.append(f"场景状态：{ss.get('current', '?')}")
    area = state.get("area", {})
    if area.get("current_id"):
        lines.append(f"当前区域：{area['current_id']} | 已探索：{', '.join(area.get('visited', [])) or '无'}")

    print("\n".join(lines))


def cmd_missions(args):
    state = load_state()
    done_ids = {h["id"] for h in state["quests"]["history"]}
    available = [t for t in cfg()["quests"]["pool"] if t["id"] not in done_ids]
    if not available:
        print("🎉 所有任务已完成！")
        return
    for i, t in enumerate(available[:8], 1):
        print(f"[{i}] {t['id']} {t['type']}「{t['title']}」DC{t['dc']} 💰{t['money']}银币")
        print(f"    {t['desc']}")


def cmd_accept(args):
    state = load_state()

    # 初始化队列字段（兼容旧存档）
    if "task_queue" not in state["quests"]:
        state["quests"]["task_queue"] = []

    done_ids = {h["id"] for h in state["quests"]["history"]}
    available = [t for t in cfg()["quests"]["pool"] if t["id"] not in done_ids]
    task = next((t for t in available if t["id"] == args.task_id), None)
    if not task:
        print(f"❌ 任务 {args.task_id} 不存在或已完成")
        sys.exit(1)

    # 检查队列中是否已有此任务
    queue_ids = [t["id"] for t in state["quests"]["task_queue"]]
    if task["id"] in queue_ids:
        print(f"❌ 任务 {task['id']} 已在队列中，请勿重复接取")
        sys.exit(1)

    # 已存在 active 任务 → 推入队列（除非 --force）
    if state["quests"]["active"] and not getattr(args, 'force', False):
        state["quests"]["task_queue"].append(task)
        save_state(state)
        print(f"📋 已加入队列[{len(state['quests']['task_queue'])}]：{task['type']}「{task['title']}」")
        print(f"   ⚠️ 当前仍有进行中任务：{state['quests']['active']['title']}")
        print(f"   完成当前任务后使用 next 推进队列喵~")
        return

    state["quests"]["active"] = task
    save_state(state)
    print(f"✅ 已接取：{task['type']}「{task['title']}」DC{task['dc']} 系数{task['coef']}")


def cmd_complete(args):
    state = load_state()
    if not state["quests"]["active"]:
        print("❌ 没有进行中的任务")
        sys.exit(1)
    settlement = settle_quest(state, args.rating)
    save_state(state)
    print(json.dumps(settlement, ensure_ascii=False, indent=2))
    if settlement.get("intel_unlock"):
        print(f"\n📖 {settlement['intel_unlock']}")


def cmd_queue(args):
    """查看任务队列"""
    state = load_state()
    # 兼容旧存档
    if "task_queue" not in state["quests"]:
        state["quests"]["task_queue"] = []

    queue = state["quests"].get("task_queue", [])
    active = state["quests"].get("active")

    if active:
        print(f"🎯 进行中：{active['type']}「{active['title']}」DC{active['dc']} 系数{active['coef']} 💰{active['money']}银币")
    else:
        print("🎯 进行中：无")

    if not queue:
        print("📋 队列：空（可去 冒险者公会找接待员接任务）")
        return

    print(f"📋 队列（{len(queue)}个待处理）：")
    for i, t in enumerate(queue, 1):
        print(f"  [{i}] {t['id']} {t['type']}「{t['title']}」DC{t['dc']} 💰{t['money']}银币")


def cmd_next(args):
    """推进队列：完成当前任务后激活下一个"""
    state = load_state()
    # 兼容旧存档
    if "task_queue" not in state["quests"]:
        state["quests"]["task_queue"] = []

    if state["quests"].get("active"):
        print(f"❌ 当前有进行中任务：{state['quests']['active']['title']}")
        print(f"   请先用 complete 结算当前任务，再推进队列")
        sys.exit(1)

    queue = state["quests"]["task_queue"]
    if not queue:
        print("📋 队列为空，请去 冒险者公会找接待员接新任务喵~")
        return

    task = queue.pop(0)
    state["quests"]["task_queue"] = queue
    state["quests"]["active"] = task
    save_state(state)
    print(f"⏩ 队列推进：{task['type']}「{task['title']}」DC{task['dc']} 系数{task['coef']}")
    print(f"   📋 队列剩余 {len(queue)} 个任务")


def cmd_grow(args):
    state = load_state()
    coef = args.coef.upper()
    if coef not in SOLAVIE_DEFAULT:
        print(f"❌ 未知系数：{coef}")
        sys.exit(1)
    old = state["solavie"]["coefficients"][coef]
    new = round(min(old + args.amount, cfg()["coefficients"][coef]["max"]), 2)
    state["solavie"]["coefficients"][coef] = new

    # 亲密阈值检测
    if coef == "BOND" and new > old:
        check_bond_threshold(state, old)

    save_state(state)
    print(f"📈 {cfg()["coefficients"][coef]['emoji']} {cfg()["coefficients"][coef]['name']}({coef})：{old} → {new}（+{round(new-old,2)}）")


def cmd_bond(args):
    if not has_companion():
        print(json.dumps({"error": "无同伴不可使用 bond 命令"}, ensure_ascii=False))
        sys.exit(1)
    state = load_state()
    state["solavie"]["loyalty"] = min(100, state["solavie"]["loyalty"] + args.amount)
    old_b = state["solavie"]["coefficients"]["BOND"]
    state["solavie"]["coefficients"]["BOND"] = round(
        min(old_b + 0.05, cfg()["coefficients"]["BOND"]["max"]), 2
    )
    check_bond_threshold(state, old_b)
    save_state(state)
    print(f"❤️ 信赖：{old_b} → {state['solavie']['coefficients']['BOND']} | 忠诚度+{args.amount} → {state['solavie']['loyalty']}")


def cmd_shop(args):
    lines = ["🛒 冒险者公会 · 公会商店"]
    equip = [i for i in cfg()["shop"]["items"] if i["type"] in ("equip", "solavie")]
    for i, item in enumerate(equip, 1):
        lines.append(f"[{i}] {item['name']} | 💰{item['price']}银币 | {item['effect']}")
    if has_companion():
        gifts = [i for i in cfg()["shop"]["items"] if i["type"] == "gift"]
        if gifts:
            lines.append("── 礼物（送给随从）──")
            for i, item in enumerate(gifts, len(equip)+1):
                lines.append(f"[{i}] {item['name']} | 💰{item['price']}银币 | {item['effect']}")
    print("\n".join(lines))


def cmd_buy(args):
    state = load_state()
    idx = int(args.item_id[1:]) - 1 if args.item_id.startswith("s") or args.item_id.startswith("g") else int(args.item_id) - 1
    # 按 id 查找
    item = next((i for i in cfg()["shop"]["items"] if i["id"] == args.item_id), None)
    if not item:
        print(f"❌ 商品 {args.item_id} 不存在")
        sys.exit(1)
    if state["character"]["money"] < item["price"]:
        print(f"❌ 银币不足（需要{item['price']}，当前{state['character']['money']}）")
        sys.exit(1)
    state["character"]["money"] -= item["price"]
    name = item["name"]
    state["character"]["inventory"][name] = state["character"]["inventory"].get(name, 0) + 1
    save_state(state)
    print(f"✅ 购买了 {name}！💰剩余{state['character']['money']}银币")
    if item["type"] == "gift":
        print(f"💡 可以用 gift {item['id']} 送给你的随从")


def cmd_gift(args):
    if not has_companion():
        print(json.dumps({"error": "无同伴不可送礼"}, ensure_ascii=False))
        sys.exit(1)
    state = load_state()
    item = next((i for i in cfg()["shop"]["items"] if i["id"] == args.item_id and i["type"] == "gift"), None)
    if not item:
        print(f"❌ 礼物 {args.item_id} 不存在")
        sys.exit(1)
    if state["character"]["inventory"].get(item["name"], 0) <= 0:
        print(f"❌ 你没有 {item['name']}，先去商店购买")
        sys.exit(1)
    state["character"]["inventory"][item["name"]] -= 1
    if state["character"]["inventory"][item["name"]] <= 0:
        del state["character"]["inventory"][item["name"]]
    # 效果
    if "BOND" in item["effect"]:
        old_b = state["solavie"]["coefficients"]["BOND"]
        state["solavie"]["coefficients"]["BOND"] = round(
            min(old_b + 0.05, cfg()["coefficients"]["BOND"]["max"]), 2
        )
        check_bond_threshold(state, old_b)
    if "NURSE" in item["effect"]:
        old_n = state["solavie"]["coefficients"]["NURSE"]
        state["solavie"]["coefficients"]["NURSE"] = round(
            min(old_n + 0.03, cfg()["coefficients"]["NURSE"]["max"]), 2
        )
    state["solavie"]["loyalty"] = min(100, state["solavie"]["loyalty"] + 2)
    state["solavie"]["mood"] = "开心"
    state["solavie"]["mood_mod"] = 0.1
    save_state(state)
    print(f"🎁 随从收到了 {item['name']}！开心极了喵~ (ฅ´ω`ฅ)♡")
    print(f"💖 忠诚度+2 → {state['solavie']['loyalty']} | ❤️ 心情→开心 | {item['effect']}")


def cmd_gear(args):
    """显示角色装备栏——检定道具 + 加值条件"""
    state = load_state()
    equipment = state["character"].get("equipment", {})
    weapons = equipment.get("weapons", [])
    gear = equipment.get("gear", {})
    ammo = equipment.get("ammo_pool", {})

    lines = ["⚔️ 装备栏"]

    # 武器
    if weapons:
        lines.append("── 🔫 武器 ──")
        for w in weapons:
            status = f" [{w.get('status','')}]" if w.get("status") else ""
            owner = f" ✦{w.get('owner','')}" if w.get("owner") else ""
            tags = f" +{','.join(w.get('tags',[]))}" if w.get('tags') else ""
            lines.append(f"  {w['name']}{status}{owner} | 模板:{w['template']}{tags} | 弹匣:{w.get('mag_state','?')}")
            if w.get("desc"):
                lines.append(f"    {w['desc']}")
    else:
        lines.append("── 🔫 武器 ──")
        lines.append("  (空)")

    # 装备/道具
    if gear:
        lines.append("── 🛡️ 装备 ──")
        for name, spec in gear.items():
            bonus = spec.get("bonus", {})
            consumable = spec.get("consumable")
            bonus_str = ""
            if bonus:
                if bonus.get("type") == "ac":
                    bonus_str = f" → AC+{bonus['value']}"
                elif "skill" in bonus:
                    bonus_str = f" → {bonus['skill']}+{bonus['value']}"
                elif "skills" in bonus:
                    bonus_str = f" → {'/'.join(bonus['skills'])}+{bonus['value']}"
            cons_str = ""
            if consumable:
                cons_str = f" [剩余{consumable['charges']}次, {consumable['dice']}HP]"
            lines.append(f"  [{spec.get('slot','?')}] {name}{bonus_str}{cons_str}")
            if spec.get("desc"):
                lines.append(f"    {spec['desc']}")
    else:
        lines.append("── 🛡️ 装备 ──")
        lines.append("  (空)")

    # 弹药
    if ammo:
        active_ammo = {k: v for k, v in ammo.items() if v > 0}
        if active_ammo:
            lines.append("── 🔋 弹药 ──")
            for k, v in active_ammo.items():
                lines.append(f"  {k} ×{v}")

    print("\n".join(lines))


def cmd_use_item(args):
    """使用消耗品（便携医疗包等）"""
    state = load_state()
    equipment = state["character"].get("equipment", {})
    gear = equipment.get("gear", {})

    item_name = args.item_name
    if item_name not in gear:
        print(f"❌ 没有找到物品「{item_name}」")
        sys.exit(1)

    item = gear[item_name]
    consumable = item.get("consumable")
    if not consumable:
        print(f"❌ 「{item_name}」不是消耗品")
        sys.exit(1)

    if consumable["charges"] <= 0:
        print(f"❌ 「{item_name}」已耗尽")
        sys.exit(1)

    # 执行消耗效果
    ctype = consumable["type"]
    if ctype == "heal":
        d = Dice.roll(consumable["dice"])
        heal_amount = d["total"]
        c = state["character"]
        old_hp = c["hp"]
        c["hp"] = min(c["max_hp"], c["hp"] + heal_amount)
        actual_heal = c["hp"] - old_hp
        consumable["charges"] -= 1
        if consumable["charges"] <= 0:
            # 耗尽后移除消耗属性但保留物品（可补充）
            item["_depleted"] = True
        save_state(state)
        print(f"🩹 使用 {item_name} → 回复 {actual_heal} HP (掷骰: {'+'.join(str(r) for r in d['rolls'])}{'+' if d.get('modifier',0) else ''}{d.get('modifier','') if d.get('modifier') else ''} = {heal_amount})")
        print(f"   HP: {old_hp} → {c['hp']}/{c['max_hp']} | 剩余次数: {consumable['charges']}")
    else:
        print(f"❌ 未知消耗类型: {ctype}")


def cmd_intel(args):
    state = load_state()
    lvl = state["quests"]["intel_level"]
    tiers = cfg()["intel"]["tiers"]
    tier = tiers[lvl]
    name, desc = tier["name"], tier["desc"]
    nxt = tiers[lvl+1]["points"] if lvl < len(tiers)-1 else -1
    points = state["quests"]["intel_points"]
    print(f"📖 {name}")
    print(f"   {desc}")
    print(f"   情报点：{points}")
    if nxt > 0:
        print(f"   下一级需 {nxt} 点（还需 {nxt-points}）")
    else:
        print(f"   已达最高等级")


def _derive_direction(intim):
    """从二维计数推导当前关系方向"""
    stats = intim.get("stats", {})
    py = stats.get("physical_yes", 0)
    pn = stats.get("physical_no", 0)
    dy = stats.get("disclosed_yes", 0)
    dn = stats.get("disclosed_no", 0)

    # 单维度倾向（平局取 no）
    physical_side = "intimate" if py > pn else "reserved"
    disclosure_side = "open" if dy > dn else "private"

    dirs = cfg()["intimacy"]["directions"]
    if physical_side == "reserved" and disclosure_side == "private":
        return "father_daughter", dirs["father_daughter"]
    elif physical_side == "intimate" and disclosure_side == "open":
        return "lovers", dirs["lovers"]
    elif physical_side == "reserved" and disclosure_side == "open":
        return "siblings", dirs["siblings"]
    else:
        return "transitional", dirs["transitional"]


def cmd_intimacy(args):
    """查看亲密状态"""
    if not has_companion():
        print(json.dumps({"error": "无同伴，亲密系统不可用"}, ensure_ascii=False))
        sys.exit(1)
    state = load_state()

    if "intimacy" not in state:
        state["intimacy"] = {
            "level": 0,
            "events": [],
            "stats": {
                "physical_yes": 0, "physical_no": 0,
                "disclosed_yes": 0, "disclosed_no": 0,
            },
            "pending_event": False,
        }
        save_state(state)

    intim = state["intimacy"]
    stats = intim.get("stats", {})
    dir_key, dir_label = _derive_direction(intim)

    print(f"💕 亲密等级：Lv.{intim['level']}")
    print(f"   方向倾向：{dir_label}")
    print(f"   肉体亲密：✅ {stats.get('physical_yes', 0)} / ❌ {stats.get('physical_no', 0)}")
    print(f"   过去分享：✅ {stats.get('disclosed_yes', 0)} / ❌ {stats.get('disclosed_no', 0)}")

    events = intim.get("events", [])
    if events:
        print(f"   事件历史：")
        d = cfg()["intimacy"]["directions"]
        dir_names = {
            "father_daughter": d["father_daughter"].split("（")[0],
            "lovers": d["lovers"].split("（")[0],
            "siblings": d["siblings"].split("（")[0],
            "transitional": d["transitional"].split("（")[0],
            None: "待定",
        }
        for ev in events[-5:]:
            phy = "✅" if ev.get("physical") else ("❌" if ev.get("physical") is False else "?")
            dis = "✅" if ev.get("disclosed") else ("❌" if ev.get("disclosed") is False else "?")
            dir_name = dir_names.get(ev.get("direction"), "?")
            print(f"      [Lv.{ev['level']}] 回合{ev.get('turn','?')} 肉体{phy} 分享{dis} → {dir_name}")
    else:
        print(f"   事件历史：无")

    if intim.get("pending_event"):
        print(f"\n⚠️ 有待响应的亲密事件！运行 intimacy-event --physical yes|no --disclosed yes|no")


def cmd_intimacy_event(args):
    """记录一次亲密事件的二维选择"""
    if not has_companion():
        print(json.dumps({"error": "无同伴，亲密系统不可用"}, ensure_ascii=False))
        sys.exit(1)
    state = load_state()

    if "intimacy" not in state:
        print("❌ 尚未触发任何亲密事件。BOND 跨越整数阈值时自动触发。")
        sys.exit(1)

    intim = state["intimacy"]

    if not intim.get("pending_event"):
        print("❌ 当前没有待响应的亲密事件。")
        print(f"   当前亲密等级：Lv.{intim.get('level', 0)}")
        sys.exit(1)

    # 解析 --physical 和 --disclosed
    physical = None
    disclosed = None
    if hasattr(args, 'physical'):
        phys_raw = args.physical.lower()
        if phys_raw in ("yes", "true", "y", "1"):
            physical = True
        elif phys_raw in ("no", "false", "n", "0"):
            physical = False
        else:
            print(f"❌ --physical 必须是 yes 或 no，收到：{args.physical}")
            sys.exit(1)

    if hasattr(args, 'disclosed'):
        disc_raw = args.disclosed.lower()
        if disc_raw in ("yes", "true", "y", "1"):
            disclosed = True
        elif disc_raw in ("no", "false", "n", "0"):
            disclosed = False
        else:
            print(f"❌ --disclosed 必须是 yes 或 no，收到：{args.disclosed}")
            sys.exit(1)

    if physical is None or disclosed is None:
        print("❌ 必须同时指定 --physical 和 --disclosed")
        sys.exit(1)

    # 更新统计
    stats = intim.setdefault("stats", {
        "physical_yes": 0, "physical_no": 0,
        "disclosed_yes": 0, "disclosed_no": 0,
    })
    stats["physical_yes"] = stats.get("physical_yes", 0) + (1 if physical else 0)
    stats["physical_no"] = stats.get("physical_no", 0) + (0 if physical else 1)
    stats["disclosed_yes"] = stats.get("disclosed_yes", 0) + (1 if disclosed else 0)
    stats["disclosed_no"] = stats.get("disclosed_no", 0) + (0 if disclosed else 1)

    # 推导方向并回填待定事件
    _, dir_label = _derive_direction(intim)
    resolved = 0
    for event in reversed(intim.get("events", [])):
        if event.get("direction") is None and event.get("physical") is None:
            event["physical"] = physical
            event["disclosed"] = disclosed
            # 用当前方向回填
            dir_key, _ = _derive_direction(intim)
            event["direction"] = dir_key
            resolved += 1
        elif event.get("direction") is not None:
            break

    intim["pending_event"] = False
    save_state(state)

    print(f"💕 亲密事件已记录！")
    print(f"   肉体亲密：{'✅ 是' if physical else '❌ 否'}  |  过去分享：{'✅ 是' if disclosed else '❌ 否'}")
    if resolved > 1:
        print(f"   （同时结算了 {resolved} 个待定事件）")
    print(f"   当前方向：{dir_label}")
    print(f"   累计计数 — 肉体 yes={stats['physical_yes']}/no={stats['physical_no']}  "
          f"分享 yes={stats['disclosed_yes']}/no={stats['disclosed_no']}")


# ═══════════════════════════════════════════
#  辅助系统命令：训练 / DC暗示 / 系统参考
# ═══════════════════════════════════════════

def cmd_train(args):
    """训练系统：查看场景表或计算成长分配"""
    if args.list_scenes:
        print("📋 训练场景对照表：")
        print(f"  {'场景':<16} {'主练':<8} {'副练':<16} {'范例'}")
        for s in cfg()["training"]["scenarios"]:
            subs = ", ".join(s["sub"])
            print(f"  {s['scene']:<16} {s['main']:<8} {subs:<16} {s['example']}")
        return

    if args.coef:
        coef = args.coef.upper()
        if coef not in cfg()["coefficients"]:
            print(f"❌ 未知系数：{coef}")
            sys.exit(1)

        rating = args.rating or "success"
        gt = cfg()["training"]["growth_table"]
        if rating not in gt:
            print(f"❌ 未知评级：{rating}（可选：critfail/fail/partial/success/great/legend）")
            sys.exit(1)

        g = gt[rating]
        lo, hi, main_pct = g["lo"], g["hi"], g["main_pct"]
        mid = round((lo + hi) / 2, 2)
        main_gain = round(mid * main_pct, 2)

        # 查找匹配的训练场景
        matched = [s for s in cfg()["training"]["scenarios"] if s["main"] == coef]
        scene_info = matched[0] if matched else None

        print(f"🎯 训练建议：{coef} 评级={rating}")
        print(f"   成长总量：{lo}~{hi}（推荐 {mid}）")
        print(f"   主系数 {coef}：+{main_gain}（{int(main_pct*100)}%）")
        if scene_info:
            subs = scene_info["sub"]
            sub_gain = round((mid - main_gain) / len(subs), 2) if subs else 0
            for sub in subs:
                print(f"   副系数 {sub}：+{sub_gain}")
            print(f"   场景：{scene_info['scene']} — {scene_info['example']}")
        else:
            print(f"   ⚠️ 无匹配训练场景，请自定义分配")

        print(f"\n   执行：python ttrpg.py grow {coef} {main_gain}")
        if scene_info and scene_info["sub"]:
            for sub in scene_info["sub"]:
                print(f"         python ttrpg.py grow {sub} {sub_gain}")
        return

    # 无参数默认显示场景表
    print("📋 训练场景对照表：")
    print(f"  {'场景':<16} {'主练':<8} {'副练':<16} {'范例'}")
    for s in cfg()["training"]["scenarios"]:
        subs = ", ".join(s["sub"])
        print(f"  {s['scene']:<16} {s['main']:<8} {subs:<16} {s['example']}")
    print("\n💡 用法：python ttrpg.py train <系数> <评级>  例：train TALK fail")


def cmd_dc_hint(args):
    """根据DC值输出NPC式难度暗示（文案来自战役配置）"""
    dc = args.dc
    hints_config = cfg()["dc_hints"]
    if dc <= 10:
        hints = hints_config["easy"]
        tier = "轻松"
    elif dc <= 14:
        hints = hints_config["medium"]
        tier = "有挑战"
    else:
        hints = hints_config["hard"]
        tier = "高风险"
    import random as _random
    print(f"💬 难度暗示 (DC≤{dc}→{tier})：")
    print(f"   「{_random.choice(hints)}」")


def cmd_systems(args):
    """输出系统参考摘要（锻炼/亲密/追踪）"""
    c = cfg()
    print("=" * 50)
    print("🎯 日常锻炼系统")
    print("=" * 50)
    print("训练场景：")
    for s in c["training"]["scenarios"]:
        subs = ", ".join(s["sub"])
        print(f"  {s['scene']}  主练{s['main']}  副练{subs}")
    print("\n成长量表（train <系数> <评级> 查看具体数值）：")
    labels = {"critfail": "大失败", "fail": "失败", "partial": "勉强", "success": "成功", "great": "大成功", "legend": "传奇"}
    for rating, g in c["training"]["growth_table"].items():
        print(f"  {labels[rating]:<6} 总量{g['lo']}~{g['hi']}  主系数{int(g['main_pct']*100)}%")

    if has_companion():
        print("\n" + "=" * 50)
        print("💕 亲密系统")
        print("=" * 50)
        print("触发：BOND系数跨越整数阈值时自动触发")
        print("方向：二维模型 — 肉体亲密 × 过去分享")
        print("矩阵：")
        print("                 disclosed_yes多   disclosed_no多")
        print("  physical_yes多 → 伴侣              过渡态")
        print("  physical_no多  → 兄妹              父女")
        print("命令：intimacy（查看） / intimacy-event（记录）")

    print("\n" + "=" * 50)
    print("🗺️ 剧情追踪")
    print("=" * 50)
    print("文件：plot-tracker.md")
    print("自检：矛盾检查 / 边界检查 / 伏笔检查")
    print("未闭合伏笔 ≥ 3 时优先收旧坑再开新坑")


def cmd_save(args):
    state = load_state()
    sid = datetime.now().strftime("%Y%m%d_%H%M%S")
    _, sessions_dir, _ = get_state_path()
    filepath = sessions_dir / f"session_{sid}.json"
    state["session_id"] = sid
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    # 同时更新 state.json
    save_state(state)
    print(f"💾 已保存：{filepath.name}")


def cmd_load(args):
    filepath = Path(args.file)
    if not filepath.exists():
        _, sessions_dir, _ = get_state_path()
        filepath = sessions_dir / args.file
    if not filepath.exists():
        print(f"❌ 存档不存在：{args.file}")
        sys.exit(1)
    with open(filepath, "r", encoding="utf-8") as f:
        state = json.load(f)
    save_state(state)
    print(f"📂 已加载：{filepath.name}（回合{state['narrative']['turn']}）")


def cmd_new(args):
    state = default_state()
    save_state(state)
    print("🆕 新游戏已开始！新冒险即将开始喵~")


def cmd_log(args):
    """追加叙事事件到日志"""
    state = load_state()
    event = args.text
    state["narrative"]["recent_events"].append(event)
    if len(state["narrative"]["recent_events"]) > 10:
        state["narrative"]["recent_events"] = state["narrative"]["recent_events"][-10:]
    state["narrative"]["full_log"].append({
        "turn": state["narrative"]["turn"] + 1,
        "event": event,
        "time": datetime.now().isoformat(),
    })
    state["narrative"]["turn"] += 1
    save_state(state)
    print(f"📝 回合{state['narrative']['turn']}：{event}")


def cmd_luck(args):
    """纯运气骰：d20 无修正无系数，用于大失败后的命运裁定"""
    state = load_state()
    d20 = Dice.d20()
    pending = state["quests"].get("pending_critfail")

    # 运气评级（纯 d20，不引入任何角色数值）
    if d20 <= 5:
        luck_tier, luck_text = "doomed", "☠️ 命运无情——厄运坐实，颗粒无收"
        reward_rating = "fail"
    elif d20 <= 12:
        luck_tier, luck_text = "salvage", "🍀 侥幸逃脱——挽回部分损失"
        reward_rating = "partial"
    elif d20 <= 18:
        luck_tier, luck_text = "fortune", "✨ 因祸得福——任务报酬照常，但技能已受损无法挽回"
        reward_rating = "success"
    else:
        luck_tier, luck_text = "destiny", "👑 天命所归——绝处逢生，全额报酬加额外惊喜"
        reward_rating = "great"

    result = {
        "d20": d20,
        "luck_tier": luck_tier,
        "luck_text": luck_text,
    }

    # 如果有待定的致命失败任务，用运气结果重新结算
    if pending:
        task = pending["task"]
        # 临时将任务塞回 active，用运气评级结算
        state["quests"]["active"] = task
        settlement = settle_quest(state, reward_rating)
        state["quests"]["pending_critfail"] = None
        save_state(state)
        result["settlement"] = settlement
        result["original_task"] = task["title"]
        result["reward_rating"] = reward_rating
    else:
        save_state(state)

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if pending and result.get("settlement"):
        s = result["settlement"]
        print(f"\n🎲 命运之骰：d20={d20} → {luck_text}")
        print(f"📤 重新结算：{s['task_title']}")
        print(f"   💰 +{s['money']}银币  💡 +{s['intel']}情报点")
        if s.get("intel_unlock"):
            print(f"   📖 {s['intel_unlock']}")
    elif not pending:
        print(f"\n🎲 纯运气骰：d20={d20} → {luck_text}")
        print("   （无待定任务，仅检定运气）")


# ═══════════════════════════════════════════
#  v2.2 场景状态机 — 状态转换 + 区域/线索/归档
# ═══════════════════════════════════════════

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
def _load_areas_config():
    """加载区域配置文件"""
    areas_path = SCRIPT_DIR / "config" / "areas.json"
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
    clues_path = SCRIPT_DIR / "config" / "clues.json"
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
def cmd_combat_state(args):
    """战斗状态管理：init / next / end"""
    state = load_state()

    if args.action == "init":
        cs = state["combat_state"]
        cs["active"] = True
        cs["round"] = 1
        cs["current_index"] = 0

        # 从参数解析敌人和盟友
        enemies = []
        if args.enemies:
            for i, e in enumerate(args.enemies.split(",")):
                e = e.strip()
                enemies.append({
                    "id": f"enemy_{i+1}",
                    "name": e,
                    "archetype": "light",
                    "hp": None,
                    "weapon": "pistol",
                    "alive": True,
                })
        allies = []
        if args.allies:
            for i, a in enumerate(args.allies.split(",")):
                a = a.strip()
                allies.append({
                    "id": f"ally_{i+1}",
                    "name": a,
                    "hp": None,
                    "alive": True,
                })

        cs["enemies"] = enemies
        cs["allies"] = allies

        # 构建先攻顺序
        order = ["tachimi"]
        if has_companion():
            order.append("solavie")
        for a in allies:
            order.append(a["id"])
        for e in enemies:
            order.append(e["id"])
        cs["initiative_order"] = order

        save_state(state)
        out = {
            "combat_started": True,
            "round": 1,
            "initiative_order": order,
            "enemies": enemies,
            "allies": allies,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))

    elif args.action == "next":
        cs = state["combat_state"]
        if not cs["active"]:
            print(json.dumps({"error": "没有活跃的战斗"}, ensure_ascii=False))
            sys.exit(1)

        order = cs["initiative_order"]
        current = cs["current_index"]

        # 推进到下一个存活单位
        for _ in range(len(order)):
            current = (current + 1) % len(order)
            unit_id = order[current]
            # 检查单位是否还存活
            alive = True
            for e in cs.get("enemies", []):
                if e["id"] == unit_id and not e.get("alive", True):
                    alive = False
            if alive:
                break

        cs["current_index"] = current
        if current == 0:
            cs["round"] += 1

        save_state(state)
        out = {
            "round": cs["round"],
            "current_unit": order[current],
            "initiative_order": order,
            "phase": "new_round" if current == 0 else "next_actor",
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))

    elif args.action == "end":
        cs = state["combat_state"]
        cs["active"] = False

        # 生成战斗结果摘要
        enemies_killed = [e for e in cs.get("enemies", []) if not e.get("alive", True)]
        enemies_survived = [e for e in cs.get("enemies", []) if e.get("alive", True)]

        result = {
            "combat_ended": True,
            "total_rounds": cs["round"],
            "enemies_killed": [e["name"] for e in enemies_killed],
            "enemies_survived": [e["name"] for e in enemies_survived],
            "hint": "请运行 scene-state set EXPLORE 回到探索状态",
        }
        save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    else:
        # 查看当前战斗状态
        cs = state["combat_state"]
        if not cs["active"]:
            print(json.dumps({"active": False, "hint": "没有活跃的战斗"}, ensure_ascii=False))
        else:
            order = cs["initiative_order"]
            current_idx = cs["current_index"]
            out = {
                "active": True,
                "round": cs["round"],
                "initiative_order": order,
                "current_unit": order[current_idx] if current_idx < len(order) else None,
                "enemies": cs.get("enemies", []),
                "allies": cs.get("allies", []),
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))


# ── 任务归档 ──
def cmd_mission_archive(args):
    """任务归档管理：list / add / show"""
    state = load_state()

    if args.archive_action == "list":
        archive = state.get("mission_archive", [])
        if not archive:
            print(json.dumps({"archive": [], "count": 0, "hint": "暂无已完成任务"}, ensure_ascii=False))
        else:
            summaries = [
                {
                    "mission_id": m["mission_id"],
                    "title": m["title"],
                    "completed_at": m["completed_at"],
                    "rating": m["rating"],
                }
                for m in archive
            ]
            print(json.dumps({"archive": summaries, "count": len(summaries)}, ensure_ascii=False, indent=2))

    elif args.archive_action == "add":
        archive = state.setdefault("mission_archive", [])
        active = state["quests"].get("active")

        # 生成新的归档条目
        mission_id = "unknown"
        mission_title = "未命名"
        if isinstance(active, dict):
            mission_id = active.get("id", "unknown")
            mission_title = active.get("title", "未命名")
        elif isinstance(active, str):
            mission_title = active

        entry = {
            "mission_id": mission_id,
            "title": mission_title,
            "completed_at": datetime.now().isoformat(),
            "rating": args.rating or "unknown",
            "summary": args.summary or "",
            "intel_gained": 0,
            "key_discoveries": list(state["clues"].get("analyzed", [])),
            "areas_visited": list(state["area"].get("visited", [])),
            "npcs_encountered": [],
            "companion_events": [],
        }
        archive.append(entry)

        # 清空临时数据
        state["area"]["current_id"] = None
        state["area"]["objects_checked"] = []
        state["clues"]["discovered"] = []
        state["clues"]["analyzed"] = []

        save_state(state)
        print(json.dumps({
            "archived": entry["mission_id"],
            "title": entry["title"],
            "archive_count": len(archive),
            "purge": "临时上下文已清空",
        }, ensure_ascii=False, indent=2))

    elif args.archive_action == "show":
        archive = state.get("mission_archive", [])
        target = args.archive_id
        match = next((m for m in archive if m["mission_id"] == target), None)
        if not match:
            print(json.dumps({
                "error": f"未找到任务 {target}",
                "available": [m["mission_id"] for m in archive],
            }, ensure_ascii=False, indent=2))
            sys.exit(1)
        print(json.dumps(match, ensure_ascii=False, indent=2))


# ═══════════════════════════════════════════
#  主入口
# ═══════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="🎲 TTRPG 引擎 · 独立剧本模式")
    sub = parser.add_subparsers(dest="command")

    p_roll = sub.add_parser("roll", help="掷骰子")
    p_roll.add_argument("expr", help="骰子表达式，如 d10 / 3d6+2")

    p_weapon = sub.add_parser("weapon", help="武器：模板+标签组合")
    p_weapon.add_argument("template", help="武器模板 pistol/smg/assault_rifle/marksman_rifle/shotgun/lmg")
    p_weapon.add_argument("--tags", default=None, help="特性标签，逗号分隔。如 suppressed,hollow_point")

    sub.add_parser("weapons", help="武器：列出所有模板和标签")

    p_actor = sub.add_parser("actor", help="人物：类型 + CON → 人物实例")
    p_actor.add_argument("archetype", help="人物类型 normal/light/heavy/specialized")
    p_actor.add_argument("--con", type=int, default=1, help="体质修正 (默认1)")
    p_actor.add_argument("--weapon", default=None, help="武器模板")
    p_actor.add_argument("--weapon-tags", default=None, help="武器标签，逗号分隔")
    p_actor.add_argument("--armor-sp", dest="armor_sp", type=int, default=None, help="护甲SP（不指定则取类型中值）")
    p_actor.add_argument("--name", default="", help="显示名称")

    p_faction = sub.add_parser("faction", help="阵营：详情")
    p_faction.add_argument("faction_id", help="阵营ID ato/elf/mspace/other")

    sub.add_parser("factions", help="阵营：列出所有")

    p_special = sub.add_parser("special", help="阵营：特殊单位详情")
    p_special.add_argument("unit_id", help="特殊单位ID spore_infected/combat_synthetic")

    # ── 战斗命令 ──
    p_cdv = sub.add_parser("combat-dv", aliases=["cdv"], help="战斗: 计算DV")
    p_cdv.add_argument("range", help="point_blank/near/medium/long/extreme")
    p_cdv.add_argument("--cover", default="half", help="掩体 half/full/fragile/solid")
    p_cdv.add_argument("--killzone", action="store_true", help="致命通道")

    p_creact = sub.add_parser("combat-react", aliases=["creact"], help="战斗: 反应检定")
    p_creact.add_argument("--pc-dex", type=int, default=2, dest="pc_dex")
    p_creact.add_argument("--pc-percep", type=int, default=2, dest="pc_percep")
    p_creact.add_argument("--enemy-dex", type=int, default=0, dest="enemy_dex")
    p_creact.add_argument("--enemy-percep", type=int, default=2, dest="enemy_percep")

    p_catk = sub.add_parser("combat-attack", aliases=["catk"], help="战斗: 攻击结算")
    p_catk.add_argument("template", help="武器模板")
    p_catk.add_argument("range", help="射程")
    p_catk.add_argument("--weapon-tags", default=None, dest="weapon_tags")
    p_catk.add_argument("--cover", default="half")
    p_catk.add_argument("--killzone", action="store_true")
    p_catk.add_argument("--visibility", default=None)
    p_catk.add_argument("--att-dex", type=int, default=2, dest="att_dex")
    p_catk.add_argument("--att-skill", type=int, default=2, dest="att_skill")
    p_catk.add_argument("--att-armor", type=int, default=1, dest="att_armor")
    p_catk.add_argument("--att-con", type=int, default=1, dest="att_con")
    p_catk.add_argument("--att-name", default="攻击者", dest="att_name")
    p_catk.add_argument("--def-armor", type=int, default=2, dest="def_armor")
    p_catk.add_argument("--def-con", type=int, default=1, dest="def_con")
    p_catk.add_argument("--def-name", default="目标", dest="def_name")

    p_creload = sub.add_parser("combat-reload", aliases=["creload"], help="战斗: 弹匣管理")
    p_creload.add_argument("action", choices=["fire", "reload", "check"])
    p_creload.add_argument("--state", default="half")
    p_creload.add_argument("--mode", default="single", choices=["single", "burst", "auto", "suppress"])

    sub.add_parser("combat-bodypart", aliases=["cbp"], help="战斗: 随机部位")

    p_stress = sub.add_parser("stress", help="压力: 认知负荷管理")
    p_stress.add_argument("action", choices=["apply", "rest", "check"])
    p_stress.add_argument("event", nargs="?", default=None, help="压力事件 (apply时必填)")

    p_check = sub.add_parser("check", help="执行检定 (D10+STAT+SKILL vs DV)")
    p_check.add_argument("attr", help="属性缩写 STR/DEX/CON/INT/WIS/CHA")
    p_check.add_argument("dc", type=int, help="难度等级")
    p_check.add_argument("coef", nargs="?", default=None, help="技能 系数:子技能（如 SHOOT:手枪, PERCP:侦查）或旧式简写 STLTH")
    p_check.add_argument("--solo", action="store_true", help="独行模式：不使用同伴加成")
    p_check.add_argument("--focus", action="store_true", dest="focus", help="消耗 1 点专注值，本次 d10 +2（仅限 solo 模式）")

    sub.add_parser("status", help="输出状态JSON")
    sub.add_parser("scene", help="输出场景快照（给Claude）")
    sub.add_parser("missions", help="可接任务列表")

    p_accept = sub.add_parser("accept", help="接取任务")
    p_accept.add_argument("task_id", help="任务ID，如 q003")
    p_accept.add_argument("--force", action="store_true", help="强制覆盖当前任务（危险，仅GM排错用）")

    p_complete = sub.add_parser("complete", help="结算任务")
    p_complete.add_argument("rating", choices=["fail","partial","success","great","legend"])

    sub.add_parser("queue", help="查看任务队列")
    sub.add_parser("next", help="推进队列：完成当前任务后激活下一个")

    p_grow = sub.add_parser("grow", help="随从系数成长")
    p_grow.add_argument("coef", help="系数缩写")
    p_grow.add_argument("amount", type=float, help="成长量")

    p_bond = sub.add_parser("bond", help="信赖/忠诚度提升")
    p_bond.add_argument("amount", type=int, help="忠诚度提升量")

    sub.add_parser("shop", help="商店列表")

    p_buy = sub.add_parser("buy", help="购买物品")
    p_buy.add_argument("item_id", help="物品ID")

    p_gift = sub.add_parser("gift", help="送礼物")
    p_gift.add_argument("item_id", help="礼物ID")

    sub.add_parser("gear", help="装备栏：列出检定道具")

    p_use = sub.add_parser("use", help="使用消耗品")
    p_use.add_argument("item_name", help="消耗品名称")

    sub.add_parser("intel", help="情报等级")

    # 辅助系统命令
    p_train = sub.add_parser("train", help="训练系统：查看场景表或计算成长")
    p_train.add_argument("coef", nargs="?", default=None, help="系数缩写（可选）")
    p_train.add_argument("rating", nargs="?", default=None, help="评级（可选）")
    p_train.add_argument("--list", dest="list_scenes", action="store_true", help="列出所有训练场景")

    p_dc_hint = sub.add_parser("dc-hint", help="薇儿式难度暗示")
    p_dc_hint.add_argument("dc", type=int, help="DC数值")

    sub.add_parser("systems", help="系统参考摘要（锻炼/亲密/追踪）")

    sub.add_parser("intimacy", help="查看亲密状态")

    p_intimacy_event = sub.add_parser("intimacy-event", help="记录亲密事件方向")
    p_intimacy_event.add_argument("--physical", required=True, choices=["yes", "no"],
                                   help="是否发生肉体亲密：yes / no")
    p_intimacy_event.add_argument("--disclosed", required=True, choices=["yes", "no"],
                                   help="是否分享穿越前经历：yes / no")

    sub.add_parser("save", help="存档")
    p_load = sub.add_parser("load", help="读档")
    p_load.add_argument("file", help="存档文件名")
    sub.add_parser("new", help="新游戏")
    sub.add_parser("luck", help="纯运气骰——无修正无系数，用于大失败后的命运裁定")

    p_log = sub.add_parser("log", help="追加叙事事件")
    p_log.add_argument("text", help="事件描述（一句话）")

    # ── v2.2 场景状态机命令 ──
    sub.add_parser("scene-state", help="场景状态: 查看当前状态和允许的转换")

    p_ss_set = sub.add_parser("scene-state-set", aliases=["ss-set"], help="场景状态: 切换状态")
    p_ss_set.add_argument("state", help="目标状态 BASE/MISSION/EXPLORE/COMBAT")
    p_ss_set.add_argument("--rating", default=None, choices=["fail","partial","success","great","legend"],
                          help="任务评级（EXPLORE→BASE 时使用）")

    sub.add_parser("scene-state-transition", aliases=["ss-trans"], help="场景状态: 查看最近转换")

    p_area = sub.add_parser("area", help="区域: 进入区域")
    p_area.add_argument("area_id", help="区域ID")

    sub.add_parser("area-list", aliases=["areas"], help="区域: 列出相邻区域")

    p_clue_d = sub.add_parser("clue-discover", aliases=["cdisc"], help="线索: 记录发现")
    p_clue_d.add_argument("clue_id", help="线索ID")

    p_clue_a = sub.add_parser("clue-analyze", aliases=["canalyze"], help="线索: 分析")
    p_clue_a.add_argument("clue_id", help="线索ID")

    sub.add_parser("clue-list", aliases=["clues"], help="线索: 列出已发现/已分析")

    p_cs = sub.add_parser("combat-state", aliases=["cstate"], help="战斗状态: 管理")
    p_cs.add_argument("action", nargs="?", default="show",
                      choices=["init", "next", "end", "show"])
    p_cs.add_argument("--enemies", default=None, help="敌人名称，逗号分隔（init时）")
    p_cs.add_argument("--allies", default=None, help="盟友名称，逗号分隔（init时）")

    p_ma = sub.add_parser("mission-archive", aliases=["marchive"], help="任务归档: 管理")
    p_ma.add_argument("archive_action", help="list / add / show")
    p_ma.add_argument("archive_id", nargs="?", default=None, help="任务ID（show时）")
    p_ma.add_argument("--summary", default="", help="任务摘要（add时）")
    p_ma.add_argument("--rating", default=None, help="任务评级（add时，可选）")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    # 预加载配置以验证本剧本配置存在
    try:
        cfg()
    except SystemExit:
        sys.exit(1)

    cmds = {
        "roll": cmd_roll, "weapon": cmd_weapon, "weapons": cmd_weapon_list,
        "actor": cmd_actor,
        "faction": cmd_faction, "factions": cmd_faction_list, "special": cmd_special,
        "combat-dv": cmd_combat_dv, "cdv": cmd_combat_dv,
        "combat-react": cmd_combat_react, "creact": cmd_combat_react,
        "combat-attack": cmd_combat_attack, "catk": cmd_combat_attack,
        "combat-reload": cmd_combat_reload, "creload": cmd_combat_reload,
        "combat-bodypart": cmd_combat_bodypart, "cbp": cmd_combat_bodypart,
        "stress": cmd_stress,
        "check": cmd_check, "status": cmd_status,
        "scene": cmd_scene, "missions": cmd_missions, "accept": cmd_accept,
        "complete": cmd_complete, "grow": cmd_grow, "bond": cmd_bond,
        "shop": cmd_shop, "buy": cmd_buy, "gift": cmd_gift,
        "gear": cmd_gear, "use": cmd_use_item,
        "intel": cmd_intel, "train": cmd_train, "dc-hint": cmd_dc_hint,
        "systems": cmd_systems,
        "intimacy": cmd_intimacy,
        "intimacy-event": cmd_intimacy_event,
        "save": cmd_save, "load": cmd_load,
        "new": cmd_new, "log": cmd_log, "luck": cmd_luck,
        "queue": cmd_queue, "next": cmd_next,
        # v2.2 场景状态机
        "scene-state": cmd_scene_state,
        "scene-state-set": cmd_scene_state_set, "ss-set": cmd_scene_state_set,
        "scene-state-transition": cmd_scene_state_transition, "ss-trans": cmd_scene_state_transition,
        "area": cmd_area, "area-list": cmd_area_list, "areas": cmd_area_list,
        "clue-discover": cmd_clue_discover, "cdisc": cmd_clue_discover,
        "clue-analyze": cmd_clue_analyze, "canalyze": cmd_clue_analyze,
        "clue-list": cmd_clue_list, "clues": cmd_clue_list,
        "combat-state": cmd_combat_state, "cstate": cmd_combat_state,
        "mission-archive": cmd_mission_archive, "marchive": cmd_mission_archive,
    }
    cmds[args.command](args)


if __name__ == "__main__":
    main()
