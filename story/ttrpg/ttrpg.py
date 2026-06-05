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
#  路径
# ═══════════════════════════════════════════
SCRIPT_DIR = Path(__file__).parent
SESSIONS_DIR = SCRIPT_DIR / "sessions"
STATE_FILE = SESSIONS_DIR / "state.json"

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
#  塔其米属性（常量）
# ═══════════════════════════════════════════
TAQIMI = {
    "STR": {"name": "力量", "emoji": "💪", "value": 10, "mod": 0},
    "DEX": {"name": "敏捷", "emoji": "🎯", "value": 13, "mod": 1},
    "CON": {"name": "体质", "emoji": "❤️", "value": 12, "mod": 1},
    "INT": {"name": "智力", "emoji": "🧠", "value": 17, "mod": 3},
    "WIS": {"name": "感知", "emoji": "👁️", "value": 16, "mod": 3},
    "CHA": {"name": "魅力", "emoji": "💬", "value": 14, "mod": 2},
}

COEF_ATTR_MAP = {
    "SHOOT": "DEX", "STLTH": "DEX",
    "PERCP": "WIS", "NURSE": "INT",
    "TALK": "CHA", "BOND": "CHA",
}

# ═══════════════════════════════════════════
#  索拉维尔系数默认值
# ═══════════════════════════════════════════
SOLAVIE_DEFAULT = {
    "SHOOT": {"name": "射击", "emoji": "🔫", "value": 1.2, "max": 2.0},
    "STLTH": {"name": "潜行", "emoji": "🥷", "value": 1.1, "max": 1.8},
    "PERCP": {"name": "察觉", "emoji": "👁️", "value": 1.0, "max": 1.6},
    "NURSE": {"name": "护理", "emoji": "💊", "value": 0.8, "max": 1.5},
    "TALK":  {"name": "交涉", "emoji": "💬", "value": 0.5, "max": 1.2},
    "BOND":  {"name": "信赖", "emoji": "❤️", "value": 0.7, "max": 1.5},
}

# ═══════════════════════════════════════════
#  任务池
# ═══════════════════════════════════════════
TASK_POOL = [
    {"id":"q001","title":"老船长的烂牙","type":"🏥医疗","desc":"退休老船长牙痛多日，半边脸都肿了，需要拔牙和清创。","dc":10,"coef":"NURSE","money":8,"intel":1,"growth":0.05},
    {"id":"q002","title":"码头仓库的贼","type":"🔍侦查","desc":"码头仓库频繁失窃，管事怀疑是内鬼。需要夜间蹲守抓现行。","dc":13,"coef":"STLTH","money":15,"intel":2,"growth":0.05},
    {"id":"q003","title":"发烧的婴儿","type":"🏥医疗","desc":"贫民区一个三个月大的婴儿高烧不退，母亲已经守了两天两夜。","dc":12,"coef":"NURSE","money":3,"intel":1,"growth":0.05},
    {"id":"q004","title":"可疑的外地布商","type":"🔍侦查","desc":"一个外地布商在维迪港住了三周，特里娜怀疑他是大公的探子。需要潜入他的住处找到证据。","dc":15,"coef":"STLTH","money":25,"intel":3,"growth":0.08},
    {"id":"q005","title":"护送药材车队","type":"⚔️战斗","desc":"一批珍贵药材需要从码头护送到城内药铺。最近郊外有野狗群出没。","dc":11,"coef":"SHOOT","money":12,"intel":2,"growth":0.05},
    {"id":"q006","title":"酒馆斗殴调解","type":"🗣️交涉","desc":"码头酒馆里两伙工人因为工钱纠纷打了起来，需要有人出面调解。","dc":9,"coef":"TALK","money":6,"intel":1,"growth":0.04},
    {"id":"q007","title":"教索拉维尔认药草","type":"💕陪伴","desc":"索拉维尔想学认草药。带她去郊外采集并教她分辨药草。","dc":7,"coef":"BOND","money":0,"intel":1,"growth":0.10},
    {"id":"q008","title":"猎杀野狗头领","type":"⚔️战斗","desc":"郊外野狗群越来越猖獗。猎杀头领可以驱散狗群，皮毛还能卖钱。","dc":14,"coef":"SHOOT","money":20,"intel":2,"growth":0.08},
    {"id":"q009","title":"摸清商会代表底细","type":"🗣️交涉","desc":"特里娜想知道新来的商会代表是什么来头。去酒馆和他喝一杯，套他的话。","dc":12,"coef":"TALK","money":18,"intel":3,"growth":0.05},
    {"id":"q010","title":"给索拉维尔挑头饰","type":"💕陪伴","desc":"索拉维尔的头发越来越长了。带她去特里娜店里挑头饰。","dc":6,"coef":"BOND","money":0,"intel":1,"growth":0.10},
    {"id":"q011","title":"北码头走私仓库","type":"🔍侦查","desc":"有传闻说北码头第五号仓库里藏了一批走私的火药。特里娜想确认真假。","dc":16,"coef":"STLTH","money":30,"intel":4,"growth":0.08},
    {"id":"q012","title":"难产急救","type":"🏥医疗","desc":"码头工人的妻子难产。需要立即手术——但条件前所未有的恶劣。","dc":16,"coef":"NURSE","money":5,"intel":2,"growth":0.08},
]

SHOP_ITEMS = [
    {"id":"s1","name":"外伤药膏（3次）","price":5,"type":"equip","effect":"恢复1d4 HP"},
    {"id":"s2","name":"柳树皮退热药（3次）","price":3,"type":"equip","effect":"治疗发热/感染"},
    {"id":"s3","name":"乙醚麻醉剂","price":15,"type":"equip","effect":"重大手术DC-2"},
    {"id":"s4","name":"皮甲背心","price":20,"type":"equip","effect":"AC+2"},
    {"id":"s5","name":"黑火药+弹丸（10发）","price":5,"type":"equip","effect":"弹药补给"},
    {"id":"s6","name":"潜行斗篷","price":15,"type":"solavie","effect":"STLTH+0.1"},
    {"id":"s7","name":"急救包","price":8,"type":"solavie","effect":"NURSE+0.05"},
    {"id":"g1","name":"蕾丝发带","price":3,"type":"gift","effect":"心情小幅提升"},
    {"id":"g2","name":"香草皂","price":5,"type":"gift","effect":"心情中等提升"},
    {"id":"g3","name":"新围裙","price":8,"type":"gift","effect":"心情大幅提升"},
    {"id":"g4","name":"银质小镜子","price":12,"type":"gift","effect":"BOND+0.05"},
    {"id":"g5","name":"草药图鉴（带插图）","price":15,"type":"gift","effect":"BOND+0.05,NURSE+0.03"},
]

INTEL_TIERS = [
    (0,  "Lv.0 一无所知", "只知道她来自奴隶市场，银发紫瞳，从不摘下铃铛项圈"),
    (10, "Lv.1 母亲的影子", "她母亲曾是北方某贵族的宠妾，被赶出庄园后流落街头"),
    (25, "Lv.2 贵族之名", "那位贵族——塞维鲁伯爵，布兰卡德大公的远亲"),
    (45, "Lv.3 窑子里的童年", "她在窑子里长大，母亲死于肺病，被转卖多次"),
    (70, "Lv.4 异常体质", "她的异常恢复力与枪械天赋——可能不是纯血人类"),
    (100,"Lv.5 血脉真相", "她是塞维鲁伯爵的私生女。伯爵在找她——不是认亲，是灭口"),
]


# ═══════════════════════════════════════════
#  状态管理
# ═══════════════════════════════════════════
def default_state():
    return {
        "character": {
            "hp": 12, "max_hp": 12, "ac": 11,
            "money": 25,
            "inventory": {"手术器械套装": 1, "外伤药膏": 3, "柳树皮退热药": 3},
            "relationships": {
                "特里娜": {"trust": 45, "note": "Il Pavone Bianco 女掌柜"},
                "阿根": {"trust": 60, "note": "码头管事"},
            },
        },
        "solavie": {
            "coefficients": {k: v["value"] for k, v in SOLAVIE_DEFAULT.items()},
            "loyalty": 75,
            "mood": "平常",
            "mood_mod": 0.0,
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
            "turn": 0,
        },
    }


def load_state():
    SESSIONS_DIR.mkdir(exist_ok=True)
    if STATE_FILE.exists():
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return default_state()


def save_state(state):
    SESSIONS_DIR.mkdir(exist_ok=True)
    state["_updated"] = datetime.now().isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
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
    if attr not in TAQIMI:
        print(json.dumps({"error": f"未知属性：{attr}"}, ensure_ascii=False))
        sys.exit(1)

    solo = args.solo
    coef = None
    s_val = 1.0  # solo 模式默认乘算系数为 1.0

    if not solo:
        # 携带猫娘模式：需要系数
        if not args.coef:
            print(json.dumps({"error": "非solo模式必须指定系数（或加 --solo 使用独行模式）"}, ensure_ascii=False))
            sys.exit(1)
        coef = args.coef.upper()
        if coef not in COEF_ATTR_MAP:
            print(json.dumps({"error": f"未知系数：{coef}"}, ensure_ascii=False))
            sys.exit(1)
        s_val = state["solavie"]["coefficients"][coef] + state["solavie"]["mood_mod"]
        s_val = round(s_val, 2)
    else:
        # solo 模式：无系数乘算，不结算任务
        coef = args.coef.upper() if args.coef else "NONE"

    d20 = Dice.d20()
    mod = TAQIMI[attr]["mod"]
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
        "attr_name": TAQIMI[attr]["name"],
        "mod": mod,
        "base": base,
        "final": final,
        "dc": dc,
        "rating": rating,
        "rating_text": rtext,
        "solo": solo,
    }

    if not solo:
        result["coef"] = coef
        result["coef_name"] = SOLAVIE_DEFAULT[coef]["name"]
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

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if settlement:
        print(f"\n📤 任务结算：{settlement['task_title']}")
        print(f"   💰 +{settlement['money']}银币  💡 +{settlement['intel']}情报点  📈 {coef} +{settlement['growth']:.2f}")
        lvl_name = state["quests"]["intel_level"]
        for t, n, _ in INTEL_TIERS:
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
            min(old + growth, SOLAVIE_DEFAULT[coef]["max"]), 2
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
    for threshold, name, desc in INTEL_TIERS:
        if new_intel >= threshold:
            new_level = INTEL_TIERS.index((threshold, name, desc))
    if new_level > state["quests"]["intel_level"]:
        _, lname, ldesc = INTEL_TIERS[new_level]
        intel_unlock = f"情报等级提升！{lname}：{ldesc}"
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
            "attributes": {k: f"{v['value']}({'+' if v['mod']>=0 else ''}{v['mod']})" for k, v in TAQIMI.items()},
            "inventory": c["inventory"],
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
    lines.append("【当前场景】维迪港·贫民区·塔其米医馆")
    lines.append(f"塔其米：HP{c['hp']}/{c['max_hp']} AC{c['ac']} 💰{c['money']}银币 "
                  f"STR+0 DEX+1 CON+1 INT+3 WIS+3 CHA+2")
    lines.append(f"物品：{', '.join(f'{k}×{v}' for k,v in c['inventory'].items())}")

    coef_parts = []
    for k, v in s["coefficients"].items():
        emoji = SOLAVIE_DEFAULT[k]["emoji"]
        coef_parts.append(f"{emoji}{k}={v}")
    lines.append(f"索拉维尔：忠诚{s['loyalty']} 心情{s['mood']} | {' '.join(coef_parts)}")

    if q["active"]:
        a = q["active"]
        lines.append(f"当前任务：{a['id']} {a['type']}「{a['title']}」DC{a['dc']} 系数{a['coef']} 💰{a['money']}银币")
        lines.append(f"任务描述：{a['desc']}")
    else:
        lines.append("当前任务：无（可去 Il Pavone Bianco 找特里娜接任务）")

    lvl, lname, _ = INTEL_TIERS[q["intel_level"]]
    lines.append(f"情报：{lname}（{q['intel_points']}点，完成{q['completed']}任务）")

    recent = narr.get("recent_events", [])
    if recent:
        lines.append(f"最近事件：")
        for ev in recent[-3:]:
            lines.append(f"  · {ev}")

    # 亲密状态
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
    available = [t for t in TASK_POOL if t["id"] not in done_ids]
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
    available = [t for t in TASK_POOL if t["id"] not in done_ids]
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
        print("📋 队列：空（可去 Il Pavone Bianco 找特里娜接任务）")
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
        print("📋 队列为空，请去 Il Pavone Bianco 找特里娜接新任务喵~")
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
    new = round(min(old + args.amount, SOLAVIE_DEFAULT[coef]["max"]), 2)
    state["solavie"]["coefficients"][coef] = new

    # 亲密阈值检测
    if coef == "BOND" and new > old:
        check_bond_threshold(state, old)

    save_state(state)
    print(f"📈 {SOLAVIE_DEFAULT[coef]['emoji']} {SOLAVIE_DEFAULT[coef]['name']}({coef})：{old} → {new}（+{round(new-old,2)}）")


def cmd_bond(args):
    state = load_state()
    state["solavie"]["loyalty"] = min(100, state["solavie"]["loyalty"] + args.amount)
    old_b = state["solavie"]["coefficients"]["BOND"]
    state["solavie"]["coefficients"]["BOND"] = round(
        min(old_b + 0.05, SOLAVIE_DEFAULT["BOND"]["max"]), 2
    )
    check_bond_threshold(state, old_b)
    save_state(state)
    print(f"❤️ 信赖：{old_b} → {state['solavie']['coefficients']['BOND']} | 忠诚度+{args.amount} → {state['solavie']['loyalty']}")


def cmd_shop(args):
    lines = ["🛒 Il Pavone Bianco · 特里娜商店"]
    equip = [i for i in SHOP_ITEMS if i["type"] in ("equip", "solavie")]
    gifts = [i for i in SHOP_ITEMS if i["type"] == "gift"]
    for i, item in enumerate(equip, 1):
        lines.append(f"[{i}] {item['name']} | 💰{item['price']}银币 | {item['effect']}")
    for i, item in enumerate(gifts, len(equip)+1):
        lines.append(f"[{i}] {item['name']} | 💰{item['price']}银币 | {item['effect']}")
    print("\n".join(lines))


def cmd_buy(args):
    state = load_state()
    idx = int(args.item_id[1:]) - 1 if args.item_id.startswith("s") or args.item_id.startswith("g") else int(args.item_id) - 1
    # 按 id 查找
    item = next((i for i in SHOP_ITEMS if i["id"] == args.item_id), None)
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
        print(f"💡 可以用 gift {item['id']} 送给索拉维尔")


def cmd_gift(args):
    state = load_state()
    item = next((i for i in SHOP_ITEMS if i["id"] == args.item_id and i["type"] == "gift"), None)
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
            min(old_b + 0.05, SOLAVIE_DEFAULT["BOND"]["max"]), 2
        )
        check_bond_threshold(state, old_b)
    if "NURSE" in item["effect"]:
        old_n = state["solavie"]["coefficients"]["NURSE"]
        state["solavie"]["coefficients"]["NURSE"] = round(
            min(old_n + 0.03, SOLAVIE_DEFAULT["NURSE"]["max"]), 2
        )
    state["solavie"]["loyalty"] = min(100, state["solavie"]["loyalty"] + 2)
    state["solavie"]["mood"] = "开心"
    state["solavie"]["mood_mod"] = 0.1
    save_state(state)
    print(f"🎁 索拉维尔收到了 {item['name']}！她开心极了喵~ (ฅ´ω`ฅ)♡")
    print(f"💖 忠诚度+2 → {state['solavie']['loyalty']} | ❤️ 心情→开心 | {item['effect']}")


def cmd_intel(args):
    state = load_state()
    lvl = state["quests"]["intel_level"]
    _, name, desc = INTEL_TIERS[lvl]
    nxt = INTEL_TIERS[lvl+1][0] if lvl < len(INTEL_TIERS)-1 else -1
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

    if physical_side == "reserved" and disclosure_side == "private":
        return "father_daughter", "父女（守护不越界）"
    elif physical_side == "intimate" and disclosure_side == "open":
        return "lovers", "伴侣（身心接近）"
    elif physical_side == "reserved" and disclosure_side == "open":
        return "siblings", "兄妹（分享不逾矩）"
    else:
        return "transitional", "过渡态（身体近但心远）"


def cmd_intimacy(args):
    """查看亲密状态"""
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
        dir_names = {
            "father_daughter": "父女", "lovers": "伴侣",
            "siblings": "兄妹", "transitional": "过渡态", None: "待定",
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

TRAINING_SCENARIOS = [
    {"scene": "🏥 诊所接诊", "main": "TALK", "sub": ["PERCP", "NURSE"], "example": "前台接待、分诊、问病史"},
    {"scene": "🎯 射击训练", "main": "SHOOT", "sub": ["PERCP"], "example": "郊外打靶、移动目标练习"},
    {"scene": "🥷 潜行练习", "main": "STLTH", "sub": ["PERCP"], "example": "夜间追踪、无声移动"},
    {"scene": "🌿 药草研学", "main": "NURSE", "sub": ["BOND"], "example": "研读图鉴、天井种药、配药"},
    {"scene": "💕 陪伴时光", "main": "BOND", "sub": ["TALK"], "example": "逛街、送礼物、一起做饭"},
    {"scene": "🗣️ 社交实战", "main": "TALK", "sub": ["BOND"], "example": "集市采买、讨价还价、跟NPC聊天"},
]

# 训练成长量表：{评级: (总量下限, 总量上限, 主系数占比)}
TRAINING_GROWTH = {
    "critfail": (0.05, 0.08, 0.33),  # 大失败：平摊
    "fail":     (0.08, 0.12, 0.60),
    "partial":  (0.12, 0.18, 0.60),
    "success":  (0.18, 0.25, 0.60),
    "great":    (0.25, 0.35, 0.50),
    "legend":   (0.35, 0.50, 0.50),
}


def cmd_train(args):
    """训练系统：查看场景表或计算成长分配"""
    if args.list_scenes:
        print("📋 训练场景对照表：")
        print(f"  {'场景':<16} {'主练':<8} {'副练':<16} {'范例'}")
        for s in TRAINING_SCENARIOS:
            subs = ", ".join(s["sub"])
            print(f"  {s['scene']:<16} {s['main']:<8} {subs:<16} {s['example']}")
        return

    if args.coef:
        coef = args.coef.upper()
        if coef not in SOLAVIE_DEFAULT:
            print(f"❌ 未知系数：{coef}")
            sys.exit(1)

        rating = args.rating or "success"
        if rating == "critfail":
            rating = "critfail"
        if rating not in TRAINING_GROWTH:
            print(f"❌ 未知评级：{rating}（可选：critfail/fail/partial/success/great/legend）")
            sys.exit(1)

        lo, hi, main_pct = TRAINING_GROWTH[rating]
        mid = round((lo + hi) / 2, 2)
        main_gain = round(mid * main_pct, 2)

        # 查找匹配的训练场景
        matched = [s for s in TRAINING_SCENARIOS if s["main"] == coef]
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
    for s in TRAINING_SCENARIOS:
        subs = ", ".join(s["sub"])
        print(f"  {s['scene']:<16} {s['main']:<8} {subs:<16} {s['example']}")
    print("\n💡 用法：python ttrpg.py train <系数> <评级>  例：train TALK fail")


def cmd_dc_hint(args):
    """根据DC值输出特里娜式难度暗示"""
    dc = args.dc
    if dc <= 10:
        hints = [
            "这种小事，你随便走一趟就办了。",
            "不费什么劲，就当散个步。",
            "轻松活儿，你的人闭着眼睛都能干。",
        ]
    elif dc <= 14:
        hints = [
            "最近那边不太平，你最好带齐家伙。",
            "有点棘手，但对你来说不算什么。",
            "需要点真本事——不过你有。",
        ]
    else:
        hints = [
            "这事不简单，我本来想找更老练的人...",
            "说实话风险不小，你考虑清楚。",
            "我不随便给人这个活儿——你懂我的意思。",
        ]
    import random as _random
    print(f"💬 特里娜难度暗示 (DC≤{dc}→{'轻松' if dc<=10 else '有挑战' if dc<=14 else '高风险'})：")
    print(f"   「{_random.choice(hints)}」")


def cmd_systems(args):
    """输出系统参考摘要（锻炼/亲密/追踪）"""
    print("=" * 50)
    print("🎯 日常锻炼系统")
    print("=" * 50)
    print("训练场景：")
    for s in TRAINING_SCENARIOS:
        subs = ", ".join(s["sub"])
        print(f"  {s['scene']}  主练{s['main']}  副练{subs}")
    print("\n成长量表（train <系数> <评级> 查看具体数值）：")
    for rating, (lo, hi, pct) in TRAINING_GROWTH.items():
        label = {"critfail": "大失败", "fail": "失败", "partial": "勉强", "success": "成功", "great": "大成功", "legend": "传奇"}[rating]
        print(f"  {label:<6} 总量{lo}~{hi}  主系数{int(pct*100)}%")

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
    print("文件：story/ttrpg/plot-tracker.md")
    print("自检：矛盾检查 / 边界检查 / 伏笔检查")
    print("未闭合伏笔 ≥ 3 时优先收旧坑再开新坑")


def cmd_save(args):
    state = load_state()
    sid = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = SESSIONS_DIR / f"session_{sid}.json"
    state["session_id"] = sid
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    # 同时更新 state.json
    save_state(state)
    print(f"💾 已保存：{filepath.name}")


def cmd_load(args):
    filepath = Path(args.file)
    if not filepath.exists():
        filepath = SESSIONS_DIR / args.file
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
    print("🆕 新游戏已开始！索拉维尔正在医馆里等着你喵~")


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
    parser = argparse.ArgumentParser(description="🎲 花冠与火铳 · TTRPG 提词器 v2.0")
    sub = parser.add_subparsers(dest="command")

    p_roll = sub.add_parser("roll", help="掷骰子")
    p_roll.add_argument("expr", help="骰子表达式，如 d20 / 2d6+3")

    p_check = sub.add_parser("check", help="执行检定")
    p_check.add_argument("attr", help="属性缩写 STR/DEX/CON/INT/WIS/CHA")
    p_check.add_argument("dc", type=int, help="难度等级")
    p_check.add_argument("coef", nargs="?", default=None, help="索拉维尔系数 SHOOT/STLTH/PERCP/NURSE/TALK/BOND（solo模式可省略）")
    p_check.add_argument("--solo", action="store_true", help="独行模式：不使用索拉维尔系数乘算，纯靠塔其米自身属性")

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

    p_grow = sub.add_parser("grow", help="索拉维尔系数成长")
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

    p_dc_hint = sub.add_parser("dc-hint", help="特里娜式难度暗示")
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
