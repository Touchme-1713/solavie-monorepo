"""
combat/suppression.py — 🔥 压制火力系统

burst_fire (3发) 或 full_auto (10发) 触发压制。
被压制者: DV+2 / 不可从全掩体探头 / 移速减半
"""
from dataclasses import dataclass, field


@dataclass
class SuppressionState:
    """追蹤单个目标的压制状态"""
    suppressed: bool = False
    rounds_remaining: int = 0
    dv_penalty: int = 2
    cannot_peek: bool = True     # 不可从全掩体探头
    speed_halved: bool = True    # 移动减半

    def apply(self, rounds: int = 1):
        self.suppressed = True
        self.rounds_remaining = rounds

    def tick(self):
        """每回合更新"""
        if self.rounds_remaining > 0:
            self.rounds_remaining -= 1
        if self.rounds_remaining <= 0:
            self.clear()

    def clear(self):
        self.suppressed = False
        self.rounds_remaining = 0

    def to_dict(self) -> dict:
        return {
            "suppressed": self.suppressed,
            "rounds_remaining": self.rounds_remaining,
            "dv_penalty": self.dv_penalty,
            "cannot_peek": self.cannot_peek,
            "speed_halved": self.speed_halved,
        }
