"""
core/resolution.py — 🎯 代价梯度结算引擎 v2.0

检定公式: D10 + STAT + SKILL vs DV
结果不再是二元通过/失败，而是 6 级代价梯度。
"""
from typing import NamedTuple


class CheckResult(NamedTuple):
    """检定结果"""

    d10: int               # D10 原始骰值
    stat: str              # 属性缩写
    stat_mod: int          # 属性修正
    skill: str             # 技能名 (如 "SHOOT:手枪")
    skill_value: int       # 技能值
    bonus: int             # 同伴加成
    gear_bonus: int        # 装备加值
    dv: int                # 难度值
    total: int             # D10 + STAT + SKILL + BONUS + GEAR
    diff: int              # total - dv
    rating: str            # crit_success / full_success / partial_success / failure_with_progress / failure / crit_failure
    rating_text: str       # 中文描述
    cost: str | None       # 代价描述（仅部分评级有）


# 代价梯度表
COST_GRADIENT = [
    {"diff_min": 6, "rating": "crit_success",
     "text": "🔥 暴击成功", "cost": None,
     "narrative": "额外效果，无代价"},
    {"diff_min": 3, "rating": "full_success",
     "text": "✅ 完全成功", "cost": None,
     "narrative": "标准达成"},
    {"diff_min": 0, "rating": "partial_success",
     "text": "⚠️ 成功但有代价", "cost": "次要负面：达成目标但触发折损",
     "narrative": "达成目标 + 触发次要负面"},
    {"diff_min": -3, "rating": "failure_with_progress",
     "text": "↪️ 失败但推进", "cost": None,
     "narrative": "未达成但获得信息/局势改变"},
    {"diff_min": -6, "rating": "failure",
     "text": "❌ 失败", "cost": None,
     "narrative": "简单失败"},
    {"diff_min": None, "rating": "crit_failure",
     "text": "☠️ 大失败", "cost": "触发危机",
     "narrative": "失败且触发危机"},
]


def resolve_check(d10_raw: int, stat: str, stat_mod: int,
                  skill: str, skill_value: int, bonus: int,
                  gear_bonus: int, dv: int) -> CheckResult:
    """
    执行检定结算。

    参数:
        d10_raw: 原始 D10 值
        stat: 属性缩写 (STR/DEX/...)
        stat_mod: 属性修正
        skill: 技能名 (如 "SHOOT:手枪")
        skill_value: 技能等级
        bonus: 同伴加成
        dv: 难度值

    返回:
        CheckResult
    """
    # D10=1 总是大失败，D10=10 总是暴击
    if d10_raw == 1:
        total = d10_raw + stat_mod + skill_value + bonus + gear_bonus
        diff = total - dv
        return CheckResult(
            d10=d10_raw, stat=stat, stat_mod=stat_mod,
            skill=skill, skill_value=skill_value, bonus=bonus,
            gear_bonus=gear_bonus,
            dv=dv, total=total, diff=diff,
            rating="crit_failure",
            rating_text="☠️ 大失败 (自动)",
            cost="D10=1 自动大失败",
        )

    if d10_raw == 10:
        total = d10_raw + stat_mod + skill_value + bonus + gear_bonus
        diff = total - dv
        return CheckResult(
            d10=d10_raw, stat=stat, stat_mod=stat_mod,
            skill=skill, skill_value=skill_value, bonus=bonus,
            gear_bonus=gear_bonus,
            dv=dv, total=total, diff=diff,
            rating="crit_success",
            rating_text="🌟 暴击成功 (自动)",
            cost=None,
        )

    total = d10_raw + stat_mod + skill_value + bonus + gear_bonus
    diff = total - dv

    # 遍历代价梯度表
    for tier in COST_GRADIENT:
        if tier["diff_min"] is None or diff >= tier["diff_min"]:
            return CheckResult(
                d10=d10_raw, stat=stat, stat_mod=stat_mod,
                skill=skill, skill_value=skill_value, bonus=bonus,
                gear_bonus=gear_bonus,
                dv=dv, total=total, diff=diff,
                rating=tier["rating"],
                rating_text=tier["text"],
                cost=tier["cost"],
            )

    # 不应该到这里，但兜底
    return CheckResult(
        d10=d10_raw, stat=stat, stat_mod=stat_mod,
        skill=skill, skill_value=skill_value, bonus=bonus,
        gear_bonus=gear_bonus,
        dv=dv, total=total, diff=diff,
        rating="crit_failure",
        rating_text="☠️ 大失败",
        cost="触发危机",
    )
