"""
core/intimacy.py — 亲密系统逻辑

BOND 阈值检测 + 方向推导。纯状态读写，无 CLI 依赖。
"""
from datetime import datetime
from core.state import cfg


def check_bond_threshold(state: dict, old_bond: float) -> bool:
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


def derive_direction(intim: dict):
    """从二维计数推导当前关系方向。返回 (dir_key, dir_label)。"""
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
