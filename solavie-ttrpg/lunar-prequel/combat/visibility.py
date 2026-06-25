"""
combat/visibility.py — 🌫️ 视觉干扰系统

烟雾弹、粉尘、断电/黑暗 → DV修正 + 撤退窗口
"""
from enum import Enum


class VisibilityLevel(Enum):
    CLEAR = "clear"       # 无干扰
    DUST = "dust"         # 子弹激起的粉尘 → DV+2
    SMOKE = "smoke"       # 烟雾弹 → DV+3
    DARK = "dark"         # 断电/黑暗 → DV+4


VIS_DV_TABLE = {
    VisibilityLevel.CLEAR: 0,
    VisibilityLevel.DUST: 2,
    VisibilityLevel.SMOKE: 3,
    VisibilityLevel.DARK: 4,
}


def calc_visibility_dv(level: VisibilityLevel) -> int:
    """返回视觉干扰 DV 加成"""
    return VIS_DV_TABLE.get(level, 0)


def can_disengage(level: VisibilityLevel) -> bool:
    """
    视觉干扰下是否可以安全脱战（从掩体移到另一个掩体不被借机攻击）
    """
    return level in (VisibilityLevel.SMOKE, VisibilityLevel.DARK)
