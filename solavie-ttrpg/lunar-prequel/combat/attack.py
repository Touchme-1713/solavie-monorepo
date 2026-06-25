"""
combat/attack.py — ⚔️ 攻击结算引擎

五层结算链: 命中 → 穿透 → 伤害 → 部位效果 → 连锁

声音暴露标记也在此处理。
"""
import json
from pathlib import Path
from dataclasses import dataclass, field

from core.dice import Dice
from core.resolution import resolve_check
from combat.range import get_range_table
from combat.bodypart import roll_bodypart
from combat.suppression import SuppressionState
from combat.visibility import VisibilityLevel, calc_visibility_dv
from weapons.templates import Weapon
from combat.actor import Actor


@dataclass
class AttackResult:
    """一次攻击的完整结算结果"""
    # 输入
    attacker_name: str = ""
    target_name: str = ""
    weapon_template: str = ""
    range_key: str = ""
    cover_type: str = ""

    # 命中
    d10: int = 0
    attack_total: int = 0
    total_dv: int = 0
    hit: bool = False

    # 穿透
    weapon_pen: int = 0
    armor_sp: int = 0
    damage_reduction: int = 0
    armor_damaged: bool = False

    # 伤害
    damage_dice: str = ""
    damage_rolls: list[int] = field(default_factory=list)
    raw_damage: int = 0
    damage_mult: float = 1.0
    final_damage: int = 0

    # 部位
    bodypart: str = ""
    bodypart_name: str = ""
    bodypart_destroyed: bool = False
    bodypart_effect: str = ""

    # 连锁
    sound_mark: str = ""        # 声音暴露
    suppression_applied: bool = False


def roll_attack(attacker: Actor, target: Actor,
                weapon: Weapon, range_key: str,
                cover_type: str = "half",
                is_killzone: bool = False,
                visibility: VisibilityLevel = VisibilityLevel.CLEAR,
                aim_bonus: int = 0,
                dex_mod: int = 2,
                skill_value: int = 0) -> AttackResult:
    """
    执行一次完整的攻击结算。

    参数:
        attacker: 攻击者
        target: 目标
        weapon: 武器实例
        range_key: 射程键
        cover_type: 掩体类型
        is_killzone: 是否致命通道
        visibility: 视觉干扰等级
        aim_bonus: 瞄准动作加成
        dex_mod: 攻击者敏捷修正
        skill_value: 攻击者武器技能值

    返回: AttackResult
    """
    rt = get_range_table()
    result = AttackResult(
        attacker_name=attacker.name,
        target_name=target.name,
        weapon_template=weapon.template,
        range_key=range_key,
        cover_type=cover_type,
    )

    # ── ① 命中阶段 ──
    dv_info = rt.calc_dv(range_key, cover_type, is_killzone)
    total_dv = dv_info["total_dv"] + calc_visibility_dv(visibility)

    # 瞄准加成 (scoped 或 mounted)
    if "scoped" in weapon.abilities or "mounted" in weapon.abilities:
        total_dv += aim_bonus  # aim_bonus should be negative (-2)

    # 致命通道中攻击方 DV-2
    if is_killzone:
        skill_value += 2  # 守方优势

    d10 = Dice.d10()
    attack_total = d10 + dex_mod + skill_value

    result.d10 = d10
    result.attack_total = attack_total
    result.total_dv = total_dv
    result.hit = attack_total >= total_dv

    if not result.hit:
        # 未命中 → 仍然创建声音标记
        if "silent" not in weapon.abilities:
            result.sound_mark = f"{attacker.name} 在 {range_key} 距离开火 (枪声)"
        return result

    # ── 声音暴露 ──
    if "silent" in weapon.abilities:
        if range_key in ("point_blank", "near"):
            result.sound_mark = "消音武器近距射击——同一房间内仍可察觉"
        else:
            result.sound_mark = None
    else:
        result.sound_mark = f"{attacker.name} 在 {range_key} 距离开火 (枪声)"

    # ── ② 穿透阶段 ──
    result.weapon_pen = weapon.penetration
    result.armor_sp = target.armor_sp

    if weapon.penetration >= target.armor_sp:
        result.damage_reduction = 0
    else:
        result.damage_reduction = target.armor_sp - weapon.penetration
        result.armor_damaged = True
        target.armor_sp -= 1  # 护甲磨损

    # ── ③ 伤害阶段 ──
    damage_expr = weapon.damage_dice
    # 霰弹枪距离衰减
    if weapon.damage_dice_far and range_key in ("medium", "long", "extreme"):
        damage_expr = weapon.damage_dice_far

    dice_result = Dice.roll(damage_expr)
    result.damage_dice = damage_expr
    result.damage_rolls = dice_result["rolls"]
    raw_damage = dice_result["total"]
    result.raw_damage = raw_damage

    # 部位倍率
    bp = roll_bodypart()
    result.bodypart = bp["part"]
    result.bodypart_name = bp["name"]
    result.damage_mult = bp["damage_mult"]

    # 抗性应用
    resistance = 1.0
    for tag, mult in weapon.damage_multipliers.items():
        resistance *= mult

    final_damage = max(0, int((raw_damage * bp["damage_mult"] * resistance) - result.damage_reduction))
    result.final_damage = final_damage
    result.raw_damage = raw_damage

    # ── ④ 部位效果 ──
    destruction = target.take_damage(bp["part"], final_damage)
    result.bodypart_destroyed = destruction["destroyed"]
    result.bodypart_effect = destruction.get("effect", "")

    # ── ⑤ 连锁 ──
    # 压制火力检查
    if "burst" in weapon.abilities or "full_auto" in weapon.abilities:
        target.suppressed = True
        result.suppression_applied = True

    return result
