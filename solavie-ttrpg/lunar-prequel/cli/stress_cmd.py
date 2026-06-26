"""cli/stress_cmd.py — 压力管理命令"""
import json
from core.state import load_state, save_state
from stress.pressure import StressManager

def cmd_stress(args):
    state = load_state()
    if "stress" not in state["character"]:
        state["character"]["stress"] = 0

    sm = StressManager()
    sm.value = state["character"]["stress"]

    if args.action == "apply":
        result = sm.apply(args.event)
        state["character"]["stress"] = result["new_value"]
        save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "rest":
        result = sm.rest()
        state["character"]["stress"] = result["new_value"]
        save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.action == "check":
        sm.value = state["character"]["stress"]
        print(json.dumps(sm.check(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"error": "未知操作。可用: apply <event>, rest, check"}, ensure_ascii=False))


