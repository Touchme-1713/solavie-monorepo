"""
core/settlement.py — 任务结算引擎

装备加值计算 + 技能默认等级 + 任务结算（金钱/情报/系数成长）。
依赖 core.state.cfg 和 core.intimacy.check_bond_threshold。
"""
from core.state import cfg
from core.intimacy import check_bond_threshold


def compute_gear_bonus(equipment: dict, skill_name: str) -> int:
    """
    扫描角色装备，计算当前技能检定可用的装备加值。

    参数:
        equipment: character.equipment dict
        skill_name: 完整技能名，如 "TALK:交涉"、"DEX:维修"

    返回:
        累计加值（整数）
    """
    total = 0
    for _gear_name, gear_spec in equipment.get("gear", {}).items():
        bonus = gear_spec.get("bonus", {})
        if not bonus:
            continue
        # 跳过纯 ac 加值（不影响检定）
        if bonus.get("type") == "ac":
            continue
        # 精确匹配单一技能
        if bonus.get("skill") == skill_name:
            total += bonus.get("value", 0)
        # 匹配技能列表
        if skill_name in bonus.get("skills", []):
            total += bonus.get("value", 0)
    return total


def default_skill(coef_group: str) -> int:
    """获取技能组的默认等级（从 config.skills.base 读取）"""
    skills_cfg = cfg().get("skills", {})
    if coef_group in skills_cfg:
        return skills_cfg[coef_group].get("base", 1)
    return 1


def settle_quest(state: dict, rating: str) -> dict:
    """结算当前任务，返回结算信息"""
    active = state["quests"]["active"]
    rewards = {
        "fail":    {"mult": 0.0, "growth_mult": -1.0},
        "partial": {"mult": 0.5, "growth_mult": 0.6},
        "success": {"mult": 1.0, "growth_mult": 1.0},
        "great":   {"mult": 2.0, "growth_mult": 1.6},
        "legend":  {"mult": 4.0, "growth_mult": 2.0},
    }
    r = rewards.get(rating, rewards["fail"])
    money = int(active["money"] * r["mult"])
    growth = round(active["growth"] * r["growth_mult"], 2)
    intel = int(active["intel"] * r["mult"])

    # 更新状态
    state["character"]["money"] += money
    state["quests"]["completed"] += 1
    state["quests"]["intel_points"] += intel
    state["quests"]["history"].append({
        "id": active["id"], "title": active["title"], "rating": rating
    })

    # 系数成长
    coef = active["coef"]
    # 捕获 BOND 旧值用于亲密阈值检测
    old_bond = state["solavie"]["coefficients"]["BOND"] if coef == "BOND" else None
    if growth > 0:
        old = state["solavie"]["coefficients"][coef]
        state["solavie"]["coefficients"][coef] = round(
            min(old + growth, cfg()["coefficients"][coef]["max"]), 2
        )
    elif growth < 0 and coef != "BOND":
        state["solavie"]["coefficients"][coef] = round(
            max(state["solavie"]["coefficients"][coef] - 0.05, 0.3), 2
        )

    # 亲密阈值检测
    if old_bond is not None:
        check_bond_threshold(state, old_bond)

    # 情报等级
    new_intel = state["quests"]["intel_points"]
    new_level = 0
    intel_unlock = None
    for i, tier in enumerate(cfg()["intel"]["tiers"]):
        if new_intel >= tier["points"]:
            new_level = i
    if new_level > state["quests"]["intel_level"]:
        t = cfg()["intel"]["tiers"][new_level]
        intel_unlock = f"情报等级提升！{t['name']}：{t['desc']}"
    state["quests"]["intel_level"] = new_level

    task_title = active["title"]
    state["quests"]["active"] = None
    return {
        "task_title": task_title,
        "money": money,
        "growth": growth,
        "intel": intel,
        "intel_unlock": intel_unlock,
    }
