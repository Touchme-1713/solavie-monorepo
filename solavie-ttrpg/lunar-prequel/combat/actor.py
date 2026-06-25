"""
combat/actor.py — 👤 人物模板系统

四类人物类型：普通 / 轻装 / 重装 / 特化。
类型定义 HP、护甲、武器权。具体实例由 GM 引用类型 + 武器组合创建。
"""
import json
from pathlib import Path
from typing import Optional

from weapons.templates import Weapon


def _load_config() -> dict:
    """加载 config.json"""
    path = Path(__file__).parent.parent / "config.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# 武器模板 → tier 映射
TEMPLATE_TIER = {
    "pistol": "sidearm",
    "smg": "sidearm",
    "assault_rifle": "longarm",
    "marksman_rifle": "longarm",
    "shotgun": "longarm",
    "lmg": "longarm",
}


class Actor:
    """战斗单位 = 类型 + 武器 + 状态"""

    def __init__(self, archetype: str, con_mod: int = 1,
                 weapon: Optional[Weapon] = None,
                 armor_sp: Optional[int] = None,
                 name: str = "",
                 overrides: Optional[dict] = None):
        """
        参数:
            archetype: 类型 (normal/light/heavy/specialized)
            con_mod: 体质修正
            weapon: 武器实例 (Weapon 对象)
            armor_sp: 护甲 SP (None 时取类型范围中值)
            name: 显示名称
            overrides: dict，仅特化类型使用，直接覆盖所有字段
        """
        cfg = _load_config()
        self.archetype = archetype

        if archetype == "specialized" and overrides:
            # 特化：全手写
            self.name = overrides.get("name", name or "???")
            self.max_hp = overrides.get("hp", 25)
            self.armor_sp = overrides.get("armor_sp", 0)
            self.weapon = weapon  # 无限制
            self.tag_limit = 999
            self.allowed_templates = list(TEMPLATE_TIER.keys())
            self._validate_weapon = False
        else:
            ad = cfg["archetypes"][archetype]
            self.name = name or ad["name"]
            hp_base = ad["hp_base"]
            self.max_hp = hp_base + con_mod

            if armor_sp is not None:
                self.armor_sp = armor_sp
            else:
                sp_range = ad["armor_sp"]
                self.armor_sp = (sp_range[0] + sp_range[1]) // 2 if sp_range[1] > sp_range[0] else sp_range[0]

            self.tag_limit = ad["tag_limit"]
            self.allowed_templates = ad.get("allowed_templates", [])

            # 武器权校验
            self._validate_weapon = True
            if weapon:
                self._check_weapon_tier(weapon, ad)
            self.weapon = weapon

        # 运行时状态
        self.current_hp = self.max_hp
        self.body_parts = {}       # 部位 HP (战斗中初始化)
        self.body_status = {}      # 部位状态
        self.suppressed = False    # 被压制
        self.mag_state = "full"    # full / half / low / empty

    def _check_weapon_tier(self, weapon: Weapon, archetype_def: dict):
        """校验武器模板是否在类型允许范围内"""
        tier = archetype_def.get("weapon_tier")
        if tier == "none":
            raise ValueError(
                f"普通类型不能装备武器模板 '{weapon.template}'。仅可徒手或临时拾取（近战/投掷规则）。"
            )
        if tier == "any":
            return
        allowed = archetype_def.get("allowed_templates", [])
        if allowed and weapon.template not in allowed:
            raise ValueError(
                f"'{archetype_def['name']}' 类型不能使用 '{weapon.template}' 武器模板。"
                f"允许: {allowed}。特化类型无限制。"
            )
        if len(weapon.tags) > self.tag_limit:
            raise ValueError(
                f"标签数 ({len(weapon.tags)}) 超出 '{archetype_def['name']}' 类型上限 ({self.tag_limit})。"
            )

    def init_body_parts(self, bodyparts_config: Optional[dict] = None):
        """初始化部位 HP"""
        if bodyparts_config is None:
            cfg = _load_config()
            bodyparts_config = cfg["combat"]["bodyparts"]
        self.body_parts = {}
        self.body_status = {}
        for part_id, bp in bodyparts_config.items():
            self.body_parts[part_id] = bp["hp_base"]
            self.body_status[part_id] = "intact"

    def take_damage(self, part: str, damage: int) -> dict:
        """
        对指定部位造成伤害。返回部位破坏效果（如有）。

        返回: {"part": str, "damage": int, "remaining": int, "destroyed": bool, "effect": str}
        """
        if part not in self.body_parts:
            return {"part": part, "damage": damage, "remaining": 0, "destroyed": False, "effect": "无效部位"}

        self.body_parts[part] -= damage
        self.current_hp -= damage

        if self.body_parts[part] <= 0 and self.body_status[part] == "intact":
            self.body_status[part] = "destroyed"
            effect = BODYPART_DESTRUCTION.get(part, "部位破坏")
            return {
                "part": part, "damage": damage,
                "remaining": max(0, self.body_parts[part]),
                "destroyed": True, "effect": effect,
            }

        return {
            "part": part, "damage": damage,
            "remaining": max(0, self.body_parts[part]),
            "destroyed": False, "effect": None,
        }

    def is_alive(self) -> bool:
        """头部或躯干破坏 = 死亡/失去战斗力"""
        if self.body_status.get("head") == "destroyed":
            return False
        if self.body_status.get("torso") == "destroyed":
            return False
        return self.current_hp > 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "archetype": self.archetype,
            "hp": f"{self.current_hp}/{self.max_hp}",
            "armor_sp": self.armor_sp,
            "weapon": self.weapon.to_dict() if self.weapon else None,
            "body_parts": self.body_parts,
            "body_status": self.body_status,
            "suppressed": self.suppressed,
            "mag_state": self.mag_state,
            "alive": self.is_alive(),
        }


# 部位破坏效果表
BODYPART_DESTRUCTION = {
    "head": "致命伤 — 死亡/失去意识",
    "torso": "躯干破坏 — 每回合流血，持续伤害",
    "right_arm": "右臂破坏 — 无法使用该手武器",
    "left_arm": "左臂破坏 — 无法使用该手武器",
    "legs": "双腿破坏 — 移动不能",
}
