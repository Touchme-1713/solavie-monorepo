"""
stress/pressure.py — 🧠 认知负荷系统

仅适用于人类角色。双向流动: 增加 + 恢复。
合成人无此系统。
"""
import json
from pathlib import Path
from core.dice import Dice


def _load_stress_config() -> dict:
    path = Path(__file__).parent.parent / "config.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("stress", {})


class StressManager:
    """追踪单个角色的认知负荷"""

    def __init__(self):
        cfg = _load_stress_config()
        self.thresholds = cfg.get("thresholds", [])
        self.sources = cfg.get("sources", {})
        self.value = 0

    def apply(self, event: str) -> dict:
        """
        施加压力事件。

        参数:
            event: 事件键 (witness_infection, kill_human, companion_damaged, ...)

        返回: {"event": str, "change": int, "new_value": int, "threshold": dict}
        """
        source = self.sources.get(event)
        if not source:
            return {"error": f"未知压力事件: {event}。可用: {list(self.sources)}"}

        if "dice" in source:
            change = Dice.roll(source["dice"])["total"]
        elif "flat" in source:
            change = source["flat"]
        else:
            change = 0

        self.value = max(0, self.value + change)
        return {
            "event": event,
            "change": change,
            "new_value": self.value,
            "threshold": self._current_threshold(),
        }

    def rest(self) -> dict:
        """休息恢复"""
        return self.apply("rest")

    def _current_threshold(self) -> dict:
        """返回当前阈值状态"""
        for t in self.thresholds:
            if self.value <= t["max"]:
                return {
                    "value": self.value,
                    "status": t["name"],
                    "penalty": t["penalty"],
                    "max_in_tier": t["max"],
                }
        # 超出最大阈值
        return {"value": self.value, "status": "裂解", "penalty": -99, "max_in_tier": 99}

    def check(self) -> dict:
        """查询当前状态"""
        return self._current_threshold()

    def to_dict(self) -> dict:
        return {"value": self.value, "threshold": self._current_threshold()}
