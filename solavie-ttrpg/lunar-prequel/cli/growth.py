"""cli/growth.py — 成长命令：系数成长 / 羁绊提升"""
import json
import sys
from core.state import load_state, save_state, cfg
from core.intimacy import check_bond_threshold

def cmd_grow(args):
    state = load_state()
    coef = args.coef.upper()
    if coef not in cfg()["coefficients"]:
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


