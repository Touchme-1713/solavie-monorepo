"""cli/quests.py — 任务命令：列表 / 接取 / 结算 / 队列 / 归档"""
import json
import sys
from datetime import datetime
from core.state import load_state, save_state, cfg
from core.settlement import settle_quest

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


def cmd_mission_archive(args):
    """任务归档管理：list / add / show"""
    state = load_state()

    if args.archive_action == "list":
        archive = state.get("mission_archive", [])
        if not archive:
            print(json.dumps({"archive": [], "count": 0, "hint": "暂无已完成任务"}, ensure_ascii=False))
        else:
            summaries = [
                {
                    "mission_id": m["mission_id"],
                    "title": m["title"],
                    "completed_at": m["completed_at"],
                    "rating": m["rating"],
                }
                for m in archive
            ]
            print(json.dumps({"archive": summaries, "count": len(summaries)}, ensure_ascii=False, indent=2))

    elif args.archive_action == "add":
        archive = state.setdefault("mission_archive", [])
        active = state["quests"].get("active")

        # 生成新的归档条目
        mission_id = "unknown"
        mission_title = "未命名"
        if isinstance(active, dict):
            mission_id = active.get("id", "unknown")
            mission_title = active.get("title", "未命名")
        elif isinstance(active, str):
            mission_title = active

        entry = {
            "mission_id": mission_id,
            "title": mission_title,
            "completed_at": datetime.now().isoformat(),
            "rating": args.rating or "unknown",
            "summary": args.summary or "",
            "intel_gained": 0,
            "key_discoveries": list(state["clues"].get("analyzed", [])),
            "areas_visited": list(state["area"].get("visited", [])),
            "npcs_encountered": [],
            "companion_events": [],
        }
        archive.append(entry)

        # 清空临时数据
        state["area"]["current_id"] = None
        state["area"]["objects_checked"] = []
        state["clues"]["discovered"] = []
        state["clues"]["analyzed"] = []

        save_state(state)
        print(json.dumps({
            "archived": entry["mission_id"],
            "title": entry["title"],
            "archive_count": len(archive),
            "purge": "临时上下文已清空",
        }, ensure_ascii=False, indent=2))

    elif args.archive_action == "show":
        archive = state.get("mission_archive", [])
        target = args.archive_id
        match = next((m for m in archive if m["mission_id"] == target), None)
        if not match:
            print(json.dumps({
                "error": f"未找到任务 {target}",
                "available": [m["mission_id"] for m in archive],
            }, ensure_ascii=False, indent=2))
            sys.exit(1)
        print(json.dumps(match, ensure_ascii=False, indent=2))


# ═══════════════════════════════════════════
#  主入口
# ═══════════════════════════════════════════
