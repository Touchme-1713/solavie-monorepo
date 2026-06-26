"""cli/state_cmds.py — 状态命令：status / scene / 存档 / 日志 / 运气"""
import json
import sys
from datetime import datetime
from pathlib import Path
from core.state import load_state, save_state, cfg, has_companion, get_state_path, default_state
from core.dice import Dice
from core.settlement import settle_quest
from core.intimacy import derive_direction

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
            _, dir_label = derive_direction(intim)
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

