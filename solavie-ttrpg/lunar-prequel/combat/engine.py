"""
combat/engine.py — 🎯 交火触发 + 反应检定 + 退出判定

三段模型: 叙事时间 → 交火触发 → 反应检定 → 回合制 → 退出
"""
from dataclasses import dataclass, field
from enum import Enum

from core.dice import Dice
from combat.actor import Actor
from combat.initiative import CombatState, TurnOrder


class TriggerType(Enum):
    GUNFIRE = "gunfire"           # 任意一方开火
    FORCED_EXPOSURE = "exposure"  # 门被踹开/掩体被炸/光照突变
    DETECTION = "detection"       # 潜行暴露


class ReactResult(Enum):
    SEIZE = "seize"           # 抢先反应: 获得1个免费行动
    SIMULTANEOUS = "simul"    # 同时反应: 按先攻排序
    PASSIVE = "passive"       # 被动反应: 对方先动一轮


@dataclass
class EngagementResult:
    """交火触发结果"""
    trigger: TriggerType
    description: str = ""
    pc_react_roll: int = 0
    enemy_react_roll: int = 0
    result: ReactResult = ReactResult.SIMULTANEOUS
    free_action_owner: str = ""   # 谁获得了抢先行动


def check_engagement(trigger: TriggerType, description: str = "") -> dict:
    """
    检查是否可以触发交火。返回触发信息供 GM 裁决。
    交火必须由叙事触发，不做自动检测。
    """
    return {
        "trigger": trigger.value,
        "description": description,
        "enter_combat": True,
    }


def react_check(pc_dex: int, pc_perception_skill: int,
                enemy_dex: int, enemy_perception_skill: int) -> EngagementResult:
    """
    反应检定: 双方 D10 + DEX + 感知技能

    返回值决定先手:
        差值 ≥ +5: PC抢先 (1免费行动)
        差值 0~+4: 同时 (正常先攻)
        差值 ≤ -1: PC被动 (敌方先动一轮)
    """
    pc_roll = Dice.d10() + pc_dex + pc_perception_skill
    enemy_roll = Dice.d10() + enemy_dex + enemy_perception_skill
    diff = pc_roll - enemy_roll

    if diff >= 5:
        react = ReactResult.SEIZE
        owner = "pc"
    elif diff >= 0:
        react = ReactResult.SIMULTANEOUS
        owner = ""
    else:
        react = ReactResult.PASSIVE
        owner = "enemy"

    return EngagementResult(
        trigger=TriggerType.GUNFIRE,
        pc_react_roll=pc_roll,
        enemy_react_roll=enemy_roll,
        result=react,
        free_action_owner=owner,
    )


def can_exit_combat(enemies: list[Actor]) -> bool:
    """判断是否可以退出回合制"""
    # 所有敌人消失/死亡
    alive = [e for e in enemies if e.is_alive()]
    if not alive:
        return True
    return False


def check_disengage(pc_visible: list[Actor], enemies: list[Actor]) -> bool:
    """
    双方脱战判定: 拉开距离 + 均无视线 + 1回合无攻击
    实际由 GM 在叙事中判断。
    """
    return False  # 默认不可脱战，需 GM 手动判定
