"""
factions/faction.py — 🏛️ 阵营类

加载 factions.json，提供阵营分布查询和特殊单位引用。
"""
import json
from pathlib import Path
from typing import Optional


_FACTIONS_DATA = None


def _load_factions() -> dict:
    global _FACTIONS_DATA
    if _FACTIONS_DATA is None:
        path = Path(__file__).parent.parent / "factions.json"
        with open(path, "r", encoding="utf-8") as f:
            _FACTIONS_DATA = json.load(f)
    return _FACTIONS_DATA


class Faction:
    """阵营实例"""

    def __init__(self, faction_id: str):
        fd = _load_factions()
        if faction_id not in fd["factions"]:
            raise ValueError(f"未知阵营: {faction_id}。可用: {list(fd['factions'])}")
        data = fd["factions"][faction_id]

        self.id = faction_id
        self.name = data["name"]
        self.full_name = data["full_name"]
        self.distribution = data["distribution"]
        self.subunits = data.get("subunits", {})
        self.note = data.get("note", "")
        self._special_unit_ids = data.get("special_units", [])

    @property
    def special_units(self) -> list[str]:
        """返回本阵营特殊单位ID列表"""
        return self._special_unit_ids

    def has_special_unit(self, unit_id: str) -> bool:
        return unit_id in self._special_unit_ids

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "full_name": self.full_name,
            "distribution": self.distribution,
            "subunits": self.subunits,
            "special_units": self.special_units,
            "note": self.note,
        }


def list_factions() -> dict:
    """列出所有阵营"""
    fd = _load_factions()
    return {fid: fd["factions"][fid]["name"] for fid in fd["factions"]}


def get_special_unit(unit_id: str) -> dict:
    """获取特殊单位数据"""
    fd = _load_factions()
    if unit_id not in fd.get("special_units", {}):
        raise ValueError(f"未知特殊单位: {unit_id}。可用: {list(fd.get('special_units', {}))}")
    return fd["special_units"][unit_id]
