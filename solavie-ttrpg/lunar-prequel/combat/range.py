"""
combat/range.py — 🎯 射程 + 掩体 + 致命通道

从 config.json 加载距离阶梯和掩体类型。
"""
import json
from pathlib import Path


def _load_combat_config() -> dict:
    path = Path(__file__).parent.parent / "config.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["combat"]


class RangeTable:
    """射程阶梯"""

    def __init__(self):
        cfg = _load_combat_config()
        self.range_table = cfg["range_table"]
        self.cover_types = cfg["cover_types"]
        self.killzone = cfg.get("killzone", {})

    def dv_for_range(self, range_key: str) -> int:
        """根据距离键获取基础 DV"""
        if range_key not in self.range_table:
            raise ValueError(f"未知距离: {range_key}。可用: {list(self.range_table)}")
        return self.range_table[range_key]["dv"]

    def dv_for_cover(self, cover_type: str) -> int:
        """根据掩体类型获取 DV 加成"""
        if cover_type not in self.cover_types:
            raise ValueError(f"未知掩体类型: {cover_type}。可用: {list(self.cover_types)}")
        return self.cover_types[cover_type]["dv_bonus"]

    def calc_dv(self, range_key: str, cover_type: str = "half",
                is_killzone: bool = False) -> dict:
        """
        计算最终 DV。
        参数:
            range_key: point_blank/near/medium/long/extreme
            cover_type: half/full/fragile/solid
            is_killzone: 是否为致命通道
        返回:
            {"base_dv": int, "cover_dv": int, "killzone_dv": int, "total_dv": int}
        """
        base = self.dv_for_range(range_key)
        cover = self.dv_for_cover(cover_type)
        kz = self.killzone.get("dv_penalty", 0) if is_killzone else 0
        return {
            "base_dv": base,
            "cover_dv": cover,
            "killzone_dv": kz,
            "total_dv": base + cover + kz,
        }

    def get_cover_hp(self, cover_type: str) -> tuple[int, int]:
        """返回 (hp, sp)，不可破坏掩体返回 (0, 0)"""
        ct = self.cover_types.get(cover_type, {})
        if ct.get("destructible"):
            return ct.get("hp", 0), ct.get("sp", 0)
        return 0, 0


# 全局单例
_range_table = None


def get_range_table() -> RangeTable:
    global _range_table
    if _range_table is None:
        _range_table = RangeTable()
    return _range_table
