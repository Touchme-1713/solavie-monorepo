#!/usr/bin/env python3
"""
ttrpg.py — 🎲 花冠与火铳 · TTRPG 提词器 v2.0

纯 CLI 工具，不调 API，不生成叙事。
只做三件事：掷骰检定 / 管理 JSON 状态 / 输出场景快照。

用法：
  python ttrpg.py roll d20              # 掷骰
  python ttrpg.py check DEX 14 STLTH    # 检定
  python ttrpg.py status                # 状态 JSON
  python ttrpg.py scene                 # 场景快照（给 Claude）
  python ttrpg.py missions              # 可接任务
  python ttrpg.py accept q003           # 接任务
  python ttrpg.py complete success      # 结算
  python ttrpg.py grow STLTH 0.05       # 系数成长
  python ttrpg.py shop                  # 商店
  python ttrpg.py save                  # 存档
  python ttrpg.py load <file>           # 读档
  python ttrpg.py new                   # 重置
"""
import sys
import json
import random
import argparse
from pathlib import Path
from datetime import datetime

# ═══════════════════════════════════════════
#  路径 & 战役配置
# ═══════════════════════════════════════════
SCRIPT_DIR = Path(__file__).parent
CAMPAIGNS_DIR = SCRIPT_DIR / "campaigns"

# 默认战役，可通过 --campaign 参数或 CAMPAIGN 环境变量切换
import os as _os
_DEFAULT_CAMPAIGN = "default"


def get_campaign_dir(campaign_id=None):
    """获取战役目录"""
    cid = campaign_id or _os.environ.get("TTRPG_CAMPAIGN", _DEFAULT_CAMPAIGN)
    return CAMPAIGNS_DIR / cid


def load_config(campaign_id=None):
    """加载战役配置"""
    campaign_dir = get_campaign_dir(campaign_id)
    config_path = campaign_dir / "config.json"
    if not config_path.exists():
        print(f"❌ 战役配置不存在：{config_path}")
        print(f"   可用战役：")
        if CAMPAIGNS_DIR.exists():
            for d in sorted(CAMPAIGNS_DIR.iterdir()):
                if d.is_dir() and (d / "config.json").exists():
                    print(f"     - {d.name}")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_state_path(campaign_id=None):
    """获取当前战役的 state.json 路径"""
    campaign_dir = get_campaign_dir(campaign_id)
    sessions_dir = campaign_dir / "sessions"
    return campaign_dir, sessions_dir, sessions_dir / "state.json"


# 启动时加载配置
_CFG = None


def cfg():
    """懒加载战役配置"""
    global _CFG
    if _CFG is None:
        _CFG = load_config()
    return _CFG


def cfg_reset():
    """重置配置缓存（切换战役时使用）"""
    global _CFG
    _CFG = None

def has_companion():
    """判断当前战役是否启用同伴系统"""
    return cfg()["companion"].get("enabled", False)

# ═══════════════════════════════════════════
#  骰子引擎
# ═══════════════════════════════════════════
class Dice:
    @staticmethod
    def roll(expr: str) -> dict:
        """解析骰子表达式：d20, 2d6+3, 3d6-2"""
        expr = expr.strip().lower().replace(" ", "")
        modifier = 0
        mod_sign = "+"
        if "+" in expr:
            expr, m = expr.split("+", 1)
            modifier = int(m)
        elif "-" in expr and not expr.startswith("-"):
            parts = expr.split("-")
            if len(parts) == 2 and parts[1].isdigit():
                expr, m = parts
                modifier = -int(m)

        if "d" in expr:
            if expr.startswith("d"):
                count, sides = 1, int(expr[1:])
            else:
                c, s = expr.split("d")
                count = int(c) if c else 1
                sides = int(s)
        else:
            count, sides = 1, int(expr)

        rolls = [random.randint(1, sides) for _ in range(count)]
        total = sum(rolls) + modifier
        return {"expr": expr, "rolls": rolls, "modifier": modifier, "total": total}

    @staticmethod
    def d20():
        return random.randint(1, 20)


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
            "relationships": {k: dict(v) for k, v in ch["default_relationships"].items()},
        },
        "solavie": {
            "coefficients": {k: v["value"] for k, v in c["coefficients"].items()},
            "loyalty": comp["loyalty"],
            "mood": comp["mood"],
            "mood_mod": comp["mood_mod"],
        },
        "quests": {
            "active": None,
            "completed": 0,
            "intel_points": 0,
            "intel_level": 0,
            "history": [],
        },
        "narrative": {
            "recent_events": [],
            "full_log": [],
            "turn": c["scene"]["starting_turn"],
            "focus": 0,
        },
    }


def load_state(campaign_id=None):
    campaign_dir, sessions_dir, state_file = get_state_path(campaign_id)
    sessions_dir.mkdir(parents=True, exist_ok=True)
    if state_file.exists():
        with open(state_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return default_state()


def save_state(state, campaign_id=None):
    campaign_dir, sessions_dir, state_file = get_state_path(campaign_id)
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


def cmd_check(args):
    state = load_state()
    attr = args.attr.upper()
    if attr not in cfg()["character"]["attributes"]:
        print(json.dumps({"error": f"未知属性：{attr}"}, ensure_ascii=False))
        sys.exit(1)

    solo = args.solo
    consume_focus = getattr(args, 'focus', False)
    coef = None
    s_val = 1.0  # solo 模式默认乘算系数为 1.0

    if not solo:
        # 携带随从模式：需要系数
        if not args.coef:
            print(json.dumps({"error": "非solo模式必须指定系数（或加 --solo 使用独行模式）"}, ensure_ascii=False))
            sys.exit(1)
        if not has_companion():
            print(json.dumps({"error": "当前战役没有同伴！请使用 --solo 独行模式"}, ensure_ascii=False))
            sys.exit(1)
        coef = args.coef.upper()
        if coef not in cfg()["coefficients"]:
            print(json.dumps({"error": f"未知系数：{coef}"}, ensure_ascii=False))
            sys.exit(1)
        s_val = state["solavie"]["coefficients"][coef] + state["solavie"]["mood_mod"]
        s_val = round(s_val, 2)
    else:
        # solo 模式：检测专注值
        focus = state["narrative"].get("focus", 0)
        if focus > 0 and not consume_focus:
            # 有专注值但未指定消耗 → 先提示
            print(json.dumps({
                "focus_prompt": {"current": focus, "bonus": 2, "max": 3},
                "hint": f"⚡ 有 {focus} 点专注值可用！消耗后本次 d20+2。加 --focus 重新检定喵~"
            }, ensure_ascii=False, indent=2))
            sys.exit(0)
        coef = args.coef.upper() if args.coef else "NONE"

    # 掷骰（专注加成）
    d20_raw = Dice.d20()
    d20_bonus = 0
    if solo and consume_focus and focus > 0:
        d20_bonus = 2
        state["narrative"]["focus"] = focus - 1
    d20 = d20_raw + d20_bonus
    mod = cfg()["character"]["attributes"][attr]["mod"]
    base = d20 + mod

    if solo:
        final = base  # 无系数乘算
    else:
        final = round(base * s_val, 1)

    dc = args.dc

    # 评级
    if d20 == 1:
        rating, rtext = "fail", "❌ 大失败"
    elif d20 == 20:
        rating, rtext = "legend", "👑 传奇"
    elif final <= 8:
        rating, rtext = "fail", "❌ 失败"
    elif final <= 14:
        rating, rtext = "partial", "⚠️ 勉强成功"
    elif final <= 22:
        rating, rtext = "success", "✅ 成功"
    elif final <= 35:
        rating, rtext = "great", "🌟 大成功"
    else:
        rating, rtext = "legend", "👑 传奇"

    result = {
        "d20": d20,
        "attr": attr,
        "attr_name": cfg()["character"]["attributes"][attr]["name"],
        "mod": mod,
        "base": base,
        "final": final,
        "dc": dc,
        "rating": rating,
        "rating_text": rtext,
        "solo": solo,
    }
    if solo and consume_focus:
        result["focus_consumed"] = True
        result["d20_raw"] = d20_raw
        result["d20_bonus"] = d20_bonus
        result["focus_after"] = state["narrative"]["focus"]

    if not solo:
        result["coef"] = coef
        result["coef_name"] = cfg()["coefficients"][coef]["name"]
        result["coef_value"] = s_val

    # 任务结算：仅非solo模式下，且系数匹配active quest时才触发
    settlement = None
    if not solo:
        active = state["quests"].get("active")
        if active and active["coef"] == coef:
            if d20 == 1:
                state["quests"]["pending_critfail"] = {
                    "task": active,
                    "check_result": result,
                    "attr": attr,
                    "dc": dc,
                    "coef": coef,
                }
                state["quests"]["active"] = None
                save_state(state)
                result["settlement"] = None
                result["critfail_pending"] = True
                result["hint"] = "大失败！但剧情可能有转机... 使用 `luck` 命令掷纯运气骰决定命运"
            else:
                settlement = settle_quest(state, rating)
                result["settlement"] = settlement
                save_state(state)

    # solo 模式下检定成功（非失败）→ 积累专注值
    if solo and rating != 'fail' and d20_raw != 1:
        focus = state["narrative"].get("focus", 0)
        if focus < 3:
            state["narrative"]["focus"] = min(focus + 1, 3)
            result["focus_gained"] = 1
            result["focus_after"] = state["narrative"]["focus"]

    if solo:
        save_state(state)

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if settlement:
        print(f"\n📤 任务结算：{settlement['task_title']}")
        print(f"   💰 +{settlement['money']}银币  💡 +{settlement['intel']}情报点  📈 {coef} +{settlement['growth']:.2f}")
        lvl_name = state["quests"]["intel_level"]
        for t, n, _ in cfg()["intel"]["tiers"]:
            if t == state["quests"]["intel_points"]:
                pass
        if settlement.get("intel_unlock"):
            print(f"   📖 {settlement['intel_unlock']}")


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
    status = {
        "character": {
            "hp": f"{c['hp']}/{c['max_hp']}", "ac": c["ac"], "money": c["money"],
            "attributes": {k: f"{v['value']}({'+' if v['mod']>=0 else ''}{v['mod']})" for k, v in cfg()["character"]["attributes"].items()},
            "inventory": c["inventory"],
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
    lines.append(f"物品：{', '.join(f'{k}×{v}' for k,v in c['inventory'].items())}")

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
#  主入口
# ═══════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="🎲 TTRPG 引擎 · 战役无关的跑团提词器")
    parser.add_argument("--campaign", "-c", default=None, help="战役ID（默认 default）")
    sub = parser.add_subparsers(dest="command")

    p_roll = sub.add_parser("roll", help="掷骰子")
    p_roll.add_argument("expr", help="骰子表达式，如 d20 / 2d6+3")

    p_check = sub.add_parser("check", help="执行检定")
    p_check.add_argument("attr", help="属性缩写 STR/DEX/CON/INT/WIS/CHA")
    p_check.add_argument("dc", type=int, help="难度等级")
    p_check.add_argument("coef", nargs="?", default=None, help="随从系数 SHOOT/STLTH/PERCP/NURSE/TALK/BOND（solo模式可省略）")
    p_check.add_argument("--solo", action="store_true", help="独行模式：不使用随从系数乘算，纯靠角色自身属性")
    p_check.add_argument("--focus", action="store_true", dest="focus", help="消耗 1 点专注值，本次 d20 +2（仅限 solo 模式）")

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

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    # 切换战役：设置环境变量让 load_state/save_state 使用正确路径
    campaign_id = getattr(args, 'campaign', None)
    if campaign_id:
        _os.environ["TTRPG_CAMPAIGN"] = campaign_id
        cfg_reset()

    # 预加载配置以验证战役存在
    try:
        cfg()
    except SystemExit:
        sys.exit(1)

    cmds = {
        "roll": cmd_roll, "check": cmd_check, "status": cmd_status,
        "scene": cmd_scene, "missions": cmd_missions, "accept": cmd_accept,
        "complete": cmd_complete, "grow": cmd_grow, "bond": cmd_bond,
        "shop": cmd_shop, "buy": cmd_buy, "gift": cmd_gift,
        "intel": cmd_intel, "train": cmd_train, "dc-hint": cmd_dc_hint,
        "systems": cmd_systems,
        "intimacy": cmd_intimacy,
        "intimacy-event": cmd_intimacy_event,
        "save": cmd_save, "load": cmd_load,
        "new": cmd_new, "log": cmd_log, "luck": cmd_luck,
        "queue": cmd_queue, "next": cmd_next,
    }
    cmds[args.command](args)


if __name__ == "__main__":
    main()
