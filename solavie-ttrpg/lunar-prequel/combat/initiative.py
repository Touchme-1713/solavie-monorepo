"""
combat/initiative.py — ⏱️ 先攻 + 回合管理

先攻 = D10 + DEX + 感知技能
"""
from dataclasses import dataclass, field
from core.dice import Dice
from combat.actor import Actor


@dataclass
class TurnOrder:
    """回合顺序中的单个单位"""
    actor: Actor
    initiative: int = 0
    is_pc: bool = False


@dataclass
class CombatState:
    """战斗状态追踪"""
    turn: int = 0
    round_number: int = 0
    initiative_order: list[TurnOrder] = field(default_factory=list)
    current_index: int = 0
    active: bool = False

    @property
    def current_actor(self) -> TurnOrder | None:
        if 0 <= self.current_index < len(self.initiative_order):
            return self.initiative_order[self.current_index]
        return None

    def roll_initiative(self, pc: Actor, pc_perception_skill: int,
                        enemies: list[Actor], enemy_dex_mods: list[int],
                        enemy_perception_skills: list[int]):
        """掷先攻并排序（高先动）"""
        self.initiative_order = []
        self.turn = 0
        self.round_number = 1

        # PC 先攻
        pc_init = Dice.d10() + pc.armor_sp + pc_perception_skill  # 用 CON 近似
        self.initiative_order.append(TurnOrder(actor=pc, initiative=pc_init, is_pc=True))

        # 敌人先攻
        for i, enemy in enumerate(enemies):
            e_init = Dice.d10() + enemy_dex_mods[i] + enemy_perception_skills[i]
            self.initiative_order.append(TurnOrder(actor=enemy, initiative=e_init, is_pc=False))

        # 排序：先攻高 → 低
        self.initiative_order.sort(key=lambda x: x.initiative, reverse=True)
        self.current_index = 0
        self.active = True

    def next_turn(self) -> TurnOrder | None:
        """推进到下一个行动者，返回当前行动者"""
        self.turn += 1
        self.current_index += 1

        if self.current_index >= len(self.initiative_order):
            # 新一轮
            self.round_number += 1
            self.current_index = 0

            # 更新压制状态
            for to in self.initiative_order:
                if to.actor.suppressed:
                    to.actor.suppressed = False  # 压制持续 1 回合

        return self.current_actor

    def to_dict(self) -> dict:
        order = []
        for to in self.initiative_order:
            order.append({
                "name": to.actor.name,
                "initiative": to.initiative,
                "is_pc": to.is_pc,
                "hp": to.actor.current_hp,
            })
        return {
            "round": self.round_number,
            "turn": self.turn,
            "current": self.current_actor.actor.name if self.current_actor else None,
            "order": order,
            "active": self.active,
        }
