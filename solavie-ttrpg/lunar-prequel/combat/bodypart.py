"""
combat/bodypart.py — 💀 部位系统

D10 命中部位表 + 破坏效果。
"""
import json
from pathlib import Path
from core.dice import Dice


def _load_bodyparts_config() -> dict:
    path = Path(__file__).parent.parent / "config.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["combat"]["bodyparts"]


def roll_bodypart() -> dict:
    """
    D10 掷骰决定命中部位。

    返回: {"part": str, "name": str, "damage_mult": float}
    """
    cfg = _load_bodyparts_config()
    d10 = Dice.d10()

    for part_id, bp in cfg.items():
        if d10 in bp["hit_on"]:
            return {
                "part": part_id,
                "name": bp["name"],
                "damage_mult": bp["damage_mult"],
                "d10": d10,
            }

    # 兜底：躯干
    torso = cfg["torso"]
    return {"part": "torso", "name": torso["name"], "damage_mult": torso["damage_mult"], "d10": d10}


# 部位破坏效果表（从 actor.py 共享）
BODYPART_EFFECTS = {
    "head": "致命伤 — 死亡/失去意识",
    "torso": "躯干破坏 — 每回合流血",
    "right_arm": "右臂破坏 — 无法使用该手武器",
    "left_arm": "左臂破坏 — 无法使用该手武器",
    "legs": "双腿破坏 — 移动不能",
}
