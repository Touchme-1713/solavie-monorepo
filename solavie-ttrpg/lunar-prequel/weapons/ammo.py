"""
weapons/ammo.py — 🔋 弹匣焦虑系统

状态制非计数制: full → half → low → empty
"""
from enum import Enum


class MagState(Enum):
    FULL = "full"
    HALF = "half"
    LOW = "low"
    EMPTY = "empty"


# 状态转换表
FIRE_COST = {
    "single": 1,   # 单发: full→half→low→empty
    "burst": 3,    # 点射: full→half→low→empty
    "auto": 10,    # 全自动: full→half↘low
    "suppress": 5,  # 压制射击: full→half↘low
}


def consume_ammo(current: MagState, fire_mode: str) -> tuple[MagState, str]:
    """
    消耗弹药，返回新状态和警告。

    返回: (new_state, warning)
    """
    transitions = {
        MagState.FULL: {
            "single": (MagState.FULL, None),
            "burst": (MagState.FULL, None),
            "auto": (MagState.HALF, "弹匣消耗过半"),
            "suppress": (MagState.HALF, "弹匣消耗过半"),
        },
        MagState.HALF: {
            "single": (MagState.HALF, None),
            "burst": (MagState.LOW, "⚠️ 弹匣见底！下一回合只能点射或换弹"),
            "auto": (MagState.LOW, "⚠️ 弹匣见底！下一回合只能点射或换弹"),
            "suppress": (MagState.LOW, "⚠️ 弹匣见底！下一回合只能点射或换弹"),
        },
        MagState.LOW: {
            "single": (MagState.LOW, "⚠️ 弹匣见底！下一回合只能点射或换弹"),
            "burst": (MagState.EMPTY, "❌ 弹匣耗尽！必须换弹"),
            "auto": (MagState.EMPTY, "❌ 弹匣耗尽！必须换弹"),
            "suppress": (MagState.EMPTY, "❌ 弹匣耗尽！必须换弹"),
        },
        MagState.EMPTY: {
            "single": (MagState.EMPTY, "❌ 弹匣为空！必须换弹"),
            "burst": (MagState.EMPTY, "❌ 弹匣为空！必须换弹"),
            "auto": (MagState.EMPTY, "❌ 弹匣为空！必须换弹"),
            "suppress": (MagState.EMPTY, "❌ 弹匣为空！必须换弹"),
        },
    }

    new_state, warning = transitions[current][fire_mode]
    return new_state, warning


def can_reload(state: MagState) -> bool:
    """是否可以换弹"""
    return state != MagState.FULL


def reload_mag() -> tuple[MagState, str]:
    """换弹，返回满状态和提示"""
    return MagState.FULL, "🔋 弹匣已装满"
