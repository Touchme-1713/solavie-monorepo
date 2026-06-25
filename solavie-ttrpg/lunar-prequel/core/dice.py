"""
core/dice.py — 🎲 骰子引擎 v2.0

D10 核心 + D6 骰池，保留旧 d20 兼容。
"""
import random


class Dice:
    """骰子引擎。D10 为主，D6 骰池辅助。"""

    @staticmethod
    def d10() -> int:
        """掷一次 D10，返回 1-10。"""
        return random.randint(1, 10)

    @staticmethod
    def d20() -> int:
        """掷一次 D20，返回 1-20。（向后兼容）"""
        return random.randint(1, 20)

    @staticmethod
    def roll(expr: str) -> dict:
        """
        解析骰子表达式：d10, d20, 2d6+3, 3d6-2

        返回: {"expr": str, "rolls": [int], "modifier": int, "total": int}
        """
        expr = expr.strip().lower().replace(" ", "")
        modifier = 0

        # 解析修正值
        mod_parts = expr.split("+")
        if len(mod_parts) == 2 and mod_parts[1].lstrip("-").isdigit():
            expr, mod_str = mod_parts
            modifier = int(mod_str)
        elif "-" in expr:
            # 处理负修正：找到最后一个 "-" 后面跟数字的情况
            for i in range(len(expr) - 1, -1, -1):
                if expr[i] == "-" and expr[i + 1:].isdigit():
                    modifier = int(expr[i:])
                    expr = expr[:i]
                    break

        # 解析骰数
        if "d" in expr:
            if expr.startswith("d"):
                count, sides = 1, int(expr[1:])
            else:
                parts = expr.split("d")
                count = int(parts[0]) if parts[0] else 1
                sides = int(parts[1])
        else:
            count, sides = 1, int(expr)

        rolls = [random.randint(1, sides) for _ in range(count)]
        total = sum(rolls) + modifier

        return {
            "expr": expr,
            "sides": sides,
            "count": count,
            "rolls": rolls,
            "modifier": modifier,
            "total": total,
        }


def coef_to_bonus(coef_value: float) -> int:
    """
    将旧乘法系数转换为新系统的加法加成。

    旧公式: (d20 + mod) × coef
    新系统: D10 + STAT + SKILL + bonus

    映射: coef 0.5→+0, 1.0→+2, 2.0→+6
    """
    return round((coef_value - 0.5) * 4)
