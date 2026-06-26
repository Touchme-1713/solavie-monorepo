"""cli/shop.py — 商店命令：列表 / 购买 / 送礼 / 装备 / 消耗品"""
import json
import sys
from core.state import load_state, save_state, cfg, has_companion
from core.dice import Dice
from core.intimacy import check_bond_threshold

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


