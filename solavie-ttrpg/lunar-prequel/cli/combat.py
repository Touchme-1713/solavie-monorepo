"""cli/combat.py — 战斗命令：DV / 反应 / 攻击 / 弹匣 / 部位 / 状态管理"""
import json
import sys
from core.state import load_state, save_state, has_companion
from weapons.templates import Weapon
from combat.actor import Actor
from combat.attack import roll_attack
from combat.engine import react_check
from combat.range import get_range_table
from combat.bodypart import roll_bodypart
from combat.visibility import VisibilityLevel
from weapons.ammo import consume_ammo, reload_mag, MagState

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
