"""
weapons/templates.py — 🔫 武器模板 + 标签引擎

加载 weapons.json，提供 Weapon 类组合模板+标签。
正交组合：模板定义数值，标签定义机制。
"""
import json
from pathlib import Path
from typing import Optional


_WEAPONS_DATA = None


def _load_weapons_data() -> dict:
    """懒加载 weapons.json"""
    global _WEAPONS_DATA
    if _WEAPONS_DATA is None:
        path = Path(__file__).parent.parent / "weapons.json"
        with open(path, "r", encoding="utf-8") as f:
            _WEAPONS_DATA = json.load(f)
    return _WEAPONS_DATA


class Weapon:
    """武器实例 = 模板 + 标签组合"""

    def __init__(self, template: str, tags: Optional[list[str]] = None,
                 data: Optional[dict] = None):
        """
        参数:
            template: 模板ID (pistol/smg/assault_rifle/...)
            tags: 标签列表 (["suppressed", "hollow_point"])
            data: 可选，直接传入 weapons.json 数据（避免重复加载）
        """
        wd = data or _load_weapons_data()

        if template not in wd["templates"]:
            raise ValueError(f"未知武器模板: {template}。可用: {list(wd['templates'])}")

        self.template = template
        self.tags = tags or []
        self.template_data = wd["templates"][template]
        self.tag_data = {t: wd["tags"][t] for t in self.tags if t in wd["tags"]}

        # 验证标签兼容性
        errors = self._validate(wd)
        if errors:
            raise ValueError(f"标签冲突: {'; '.join(errors)}")

        # 损失标签检测
        self.lossy_tags = self._detect_lossy(wd)

        # 计算最终属性
        self._compute_stats()

    def _validate(self, wd: dict) -> list[str]:
        """验证标签兼容性，返回错误列表"""
        errors = []
        for tag in self.tags:
            tag_def = self.tag_data.get(tag)
            if not tag_def:
                continue
            compatible = tag_def.get("compatible", [])
            if compatible and self.template not in compatible:
                errors.append(f"'{tag}' 不能挂在 '{self.template}' 模板上")

        # 互斥检查
        tag_set = set(self.tags)
        for a, b in wd.get("tag_compatibility_rules", {}).get("exclusive", []):
            if a in tag_set and b in tag_set:
                errors.append(f"'{a}' 和 '{b}' 互斥，不能同时挂载")
        return errors

    def _detect_lossy(self, wd: dict) -> list[str]:
        """检测损耗标签对"""
        lossy = []
        tag_set = set(self.tags)
        for a, b in wd.get("tag_compatibility_rules", {}).get("lossy_pairs", []):
            if a in tag_set and b in tag_set:
                lossy.append(f"{a}+{b}")
        return lossy

    def _compute_stats(self):
        """根据模板+标签计算武器最终数值"""
        td = self.template_data

        # 基础属性
        self.name = td.get("name", self.template)
        self.damage_dice = td["damage"]
        self.damage_dice_far = td.get("damage_far")  # 仅霰弹等有衰减
        self.penetration = td["penetration"]
        self.optimal_range = td["optimal_range"]
        self.magazine = td["magazine"]
        self.reload_cost = td["reload_cost"]
        self.innate = td.get("innate", [])

        # 应用标签修正
        for tag_id in self.tags:
            tag = self.tag_data.get(tag_id, {})
            mods = tag.get("modifiers", {})
            if "penetration" in mods:
                mod_val = mods["penetration"]
                if tag_id in [t.split("+")[0] for t in self.lossy_tags]:
                    mod_val = mod_val // 2  # 损耗减半
                self.penetration += mod_val
            if "damage_dice_mod" in mods:
                mod_val = mods["damage_dice_mod"]
                if tag_id in [t.split("+")[0] for t in self.lossy_tags]:
                    mod_val = mod_val // 2
                # damage_dice_mod 在实际掷骰时处理

        # 特殊效果
        self.damage_multipliers = {}
        for tag in self.tags:
            tag_def = self.tag_data.get(tag, {})
            for k, v in tag_def.get("damage_multipliers", {}).items():
                mult = v
                if self.lossy_tags:
                    mult = 1.0 + (v - 1.0) / 2  # 损耗：加成减半
                self.damage_multipliers[k] = mult

        # 机制能力
        self.abilities = set()
        if "suppressed" in self.tags:
            self.abilities.add("silent")
        if "burst_fire" in self.tags:
            self.abilities.add("burst")
        if "full_auto" in self.tags:
            self.abilities.add("full_auto")
        if "scoped" in self.tags:
            self.abilities.add("scoped")
        if "mounted" in self.tags:
            self.abilities.add("mounted")
        if "reliable" in self.tags:
            self.abilities.add("reliable")
        if "compact" in self.tags:
            self.abilities.add("compact")

    def has_tag(self, tag: str) -> bool:
        return tag in self.tags

    def has_ability(self, ability: str) -> bool:
        return ability in self.abilities

    def is_lossy(self) -> bool:
        return len(self.lossy_tags) > 0

    def to_dict(self) -> dict:
        """输出武器完整属性"""
        return {
            "template": self.template,
            "name": self.name,
            "tags": self.tags,
            "damage": self.damage_dice,
            "damage_far": self.damage_dice_far,
            "penetration": self.penetration,
            "optimal_range": self.optimal_range,
            "magazine": self.magazine,
            "reload_cost": self.reload_cost,
            "innate": self.innate,
            "abilities": sorted(self.abilities),
            "damage_multipliers": self.damage_multipliers,
            "lossy": self.is_lossy(),
            "lossy_tags": self.lossy_tags,
        }

    def __repr__(self):
        tag_str = f" + [{', '.join(self.tags)}]" if self.tags else ""
        return f"Weapon({self.template}{tag_str})"


def list_templates() -> dict:
    """列出所有可用武器模板"""
    wd = _load_weapons_data()
    return {tid: td["name"] for tid, td in wd["templates"].items()}


def list_tags() -> dict:
    """列出所有特性标签及兼容模板"""
    wd = _load_weapons_data()
    return {
        tid: {
            "name": td["name"],
            "compatible": td.get("compatible", []),
            "exclusive": td.get("exclusive", []),
        }
        for tid, td in wd["tags"].items()
    }
