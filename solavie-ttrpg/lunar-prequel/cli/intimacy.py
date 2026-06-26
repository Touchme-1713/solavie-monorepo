"""cli/intimacy.py — 亲密命令：查看 / 事件记录"""
import json
import sys
from core.state import load_state, save_state, cfg, has_companion
from core.intimacy import derive_direction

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

