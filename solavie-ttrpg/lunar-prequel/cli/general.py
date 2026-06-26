"""cli/general.py — 通用命令：掷骰 / 武器 / 人物 / 阵营"""
import json
import sys
from core.dice import Dice
from weapons.templates import Weapon, list_templates
from combat.actor import Actor
from factions.faction import Faction, list_factions, get_special_unit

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


