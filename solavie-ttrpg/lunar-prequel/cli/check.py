"""cli/check.py — 检定命令 + 物品格式化"""
import json
import sys
from core.dice import Dice, coef_to_bonus
from core.resolution import resolve_check
from core.state import load_state, save_state, cfg, has_companion
from core.settlement import compute_gear_bonus, default_skill, settle_quest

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
        skill_value = char_skills.get(skill_name, default_skill(coef_group))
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


