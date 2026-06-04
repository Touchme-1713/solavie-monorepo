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
    if growth > 0:
        old = state["solavie"]["coefficients"][coef]
        state["solavie"]["coefficients"][coef] = round(
            min(old + growth, SOLAVIE_DEFAULT[coef]["max"]), 2
        )
    elif growth < 0 and coef != "BOND":
        state["solavie"]["coefficients"][coef] = round(
            max(state["solavie"]["coefficients"][coef] - 0.05, 0.3), 2
        )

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
    done_ids = {h["id"] for h in state["quests"]["history"]}
    available = [t for t in TASK_POOL if t["id"] not in done_ids]
    task = next((t for t in available if t["id"] == args.task_id), None)
    if not task:
        print(f"❌ 任务 {args.task_id} 不存在或已完成")
        sys.exit(1)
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


def cmd_grow(args):
    state = load_state()
    coef = args.coef.upper()
    if coef not in SOLAVIE_DEFAULT:
        print(f"❌ 未知系数：{coef}")
        sys.exit(1)
    old = state["solavie"]["coefficients"][coef]
    new = round(min(old + args.amount, SOLAVIE_DEFAULT[coef]["max"]), 2)
    state["solavie"]["coefficients"][coef] = new
    save_state(state)
    print(f"📈 {SOLAVIE_DEFAULT[coef]['emoji']} {SOLAVIE_DEFAULT[coef]['name']}({coef})：{old} → {new}（+{round(new-old,2)}）")


def cmd_bond(args):
    state = load_state()
    state["solavie"]["loyalty"] = min(100, state["solavie"]["loyalty"] + args.amount)
    old_b = state["solavie"]["coefficients"]["BOND"]
    state["solavie"]["coefficients"]["BOND"] = round(min(old_b + 0.05, 1.5), 2)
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
        old = state["solavie"]["coefficients"]["BOND"]
        state["solavie"]["coefficients"]["BOND"] = round(min(old + 0.05, 1.5), 2)
    if "NURSE" in item["effect"]:
        old = state["solavie"]["coefficients"]["NURSE"]
        state["solavie"]["coefficients"]["NURSE"] = round(min(old + 0.03, 1.5), 2)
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

    p_complete = sub.add_parser("complete", help="结算任务")
    p_complete.add_argument("rating", choices=["fail","partial","success","great","legend"])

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
        "intel": cmd_intel, "save": cmd_save, "load": cmd_load,
        "new": cmd_new, "log": cmd_log, "luck": cmd_luck,
    }
    cmds[args.command](args)


if __name__ == "__main__":
    main()
