"""cli/intel_train.py — 情报 / 训练 / 难度暗示 / 系统参考"""
import json
import random as _random
from core.state import load_state, save_state, cfg, has_companion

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
    dir_key, dir_label = derive_direction(intim)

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
    _, dir_label = derive_direction(intim)
    resolved = 0
    for event in reversed(intim.get("events", [])):
        if event.get("direction") is None and event.get("physical") is None:
            event["physical"] = physical
            event["disclosed"] = disclosed
            # 用当前方向回填
            dir_key, _ = derive_direction(intim)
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


