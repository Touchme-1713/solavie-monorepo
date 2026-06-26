"""
cli/main.py — TTRPG 引擎入口：argparse + 命令分发

所有命令处理函数从 cli 子模块导入。main() 由 ttrpg.py 调用。
"""
import sys
import argparse

from core.state import cfg

from cli.general import cmd_roll, cmd_weapon, cmd_weapon_list, cmd_actor, cmd_faction, cmd_faction_list, cmd_special
from cli.combat import cmd_combat_dv, cmd_combat_react, cmd_combat_attack, cmd_combat_reload, cmd_combat_bodypart, cmd_combat_state
from cli.stress_cmd import cmd_stress
from cli.check import cmd_check
from cli.state_cmds import cmd_status, cmd_scene, cmd_save, cmd_load, cmd_new, cmd_log, cmd_luck
from cli.quests import cmd_missions, cmd_accept, cmd_complete, cmd_queue, cmd_next, cmd_mission_archive
from cli.growth import cmd_grow, cmd_bond
from cli.shop import cmd_shop, cmd_buy, cmd_gift, cmd_gear, cmd_use_item
from cli.intel_train import cmd_intel, cmd_train, cmd_dc_hint, cmd_systems
from cli.intimacy import cmd_intimacy, cmd_intimacy_event
from cli.scene_state import (
    cmd_scene_state, cmd_scene_state_set, cmd_scene_state_transition,
    cmd_area, cmd_area_list, cmd_clue_discover, cmd_clue_analyze, cmd_clue_list,
)


def main():
    parser = argparse.ArgumentParser(description="🎲 TTRPG 引擎 · 灰烬纪元")
    sub = parser.add_subparsers(dest="command")

    p_roll = sub.add_parser("roll", help="掷骰子")
    p_roll.add_argument("expr", help="骰子表达式，如 d10 / 3d6+2")

    p_weapon = sub.add_parser("weapon", help="武器：模板+标签组合")
    p_weapon.add_argument("template", help="武器模板 pistol/smg/assault_rifle/marksman_rifle/shotgun/lmg")
    p_weapon.add_argument("--tags", default=None, help="特性标签，逗号分隔。如 suppressed,hollow_point")

    sub.add_parser("weapons", help="武器：列出所有模板和标签")

    p_actor = sub.add_parser("actor", help="人物：类型 + CON → 人物实例")
    p_actor.add_argument("archetype", help="人物类型 normal/light/heavy/specialized")
    p_actor.add_argument("--con", type=int, default=1, help="体质修正 (默认1)")
    p_actor.add_argument("--weapon", default=None, help="武器模板")
    p_actor.add_argument("--weapon-tags", default=None, help="武器标签，逗号分隔")
    p_actor.add_argument("--armor-sp", dest="armor_sp", type=int, default=None, help="护甲SP（不指定则取类型中值）")
    p_actor.add_argument("--name", default="", help="显示名称")

    p_faction = sub.add_parser("faction", help="阵营：详情")
    p_faction.add_argument("faction_id", help="阵营ID ato/elf/mspace/other")

    sub.add_parser("factions", help="阵营：列出所有")

    p_special = sub.add_parser("special", help="阵营：特殊单位详情")
    p_special.add_argument("unit_id", help="特殊单位ID spore_infected/combat_synthetic")

    # ── 战斗命令 ──
    p_cdv = sub.add_parser("combat-dv", aliases=["cdv"], help="战斗: 计算DV")
    p_cdv.add_argument("range", help="point_blank/near/medium/long/extreme")
    p_cdv.add_argument("--cover", default="half", help="掩体 half/full/fragile/solid")
    p_cdv.add_argument("--killzone", action="store_true", help="致命通道")

    p_creact = sub.add_parser("combat-react", aliases=["creact"], help="战斗: 反应检定")
    p_creact.add_argument("--pc-dex", type=int, default=2, dest="pc_dex")
    p_creact.add_argument("--pc-percep", type=int, default=2, dest="pc_percep")
    p_creact.add_argument("--enemy-dex", type=int, default=0, dest="enemy_dex")
    p_creact.add_argument("--enemy-percep", type=int, default=2, dest="enemy_percep")

    p_catk = sub.add_parser("combat-attack", aliases=["catk"], help="战斗: 攻击结算")
    p_catk.add_argument("template", help="武器模板")
    p_catk.add_argument("range", help="射程")
    p_catk.add_argument("--weapon-tags", default=None, dest="weapon_tags")
    p_catk.add_argument("--cover", default="half")
    p_catk.add_argument("--killzone", action="store_true")
    p_catk.add_argument("--visibility", default=None)
    p_catk.add_argument("--att-dex", type=int, default=2, dest="att_dex")
    p_catk.add_argument("--att-skill", type=int, default=2, dest="att_skill")
    p_catk.add_argument("--att-armor", type=int, default=1, dest="att_armor")
    p_catk.add_argument("--att-con", type=int, default=1, dest="att_con")
    p_catk.add_argument("--att-name", default="攻击者", dest="att_name")
    p_catk.add_argument("--def-armor", type=int, default=2, dest="def_armor")
    p_catk.add_argument("--def-con", type=int, default=1, dest="def_con")
    p_catk.add_argument("--def-name", default="目标", dest="def_name")

    p_creload = sub.add_parser("combat-reload", aliases=["creload"], help="战斗: 弹匣管理")
    p_creload.add_argument("action", choices=["fire", "reload", "check"])
    p_creload.add_argument("--state", default="half")
    p_creload.add_argument("--mode", default="single", choices=["single", "burst", "auto", "suppress"])

    sub.add_parser("combat-bodypart", aliases=["cbp"], help="战斗: 随机部位")

    p_stress = sub.add_parser("stress", help="压力: 认知负荷管理")
    p_stress.add_argument("action", choices=["apply", "rest", "check"])
    p_stress.add_argument("event", nargs="?", default=None, help="压力事件 (apply时必填)")

    p_check = sub.add_parser("check", help="执行检定 (D10+STAT+SKILL vs DV)")
    p_check.add_argument("attr", help="属性缩写 STR/DEX/CON/INT/WIS/CHA")
    p_check.add_argument("dc", type=int, help="难度等级")
    p_check.add_argument("coef", nargs="?", default=None, help="技能 系数:子技能（如 SHOOT:手枪, PERCP:侦查）或旧式简写 STLTH")
    p_check.add_argument("--solo", action="store_true", help="独行模式：不使用同伴加成")
    p_check.add_argument("--focus", action="store_true", dest="focus", help="消耗 1 点专注值，本次 d10 +2（仅限 solo 模式）")

    sub.add_parser("status", help="输出状态JSON")
    sub.add_parser("scene", help="输出场景快照（给Claude）")
    sub.add_parser("missions", help="可接任务列表")

    p_accept = sub.add_parser("accept", help="接取任务")
    p_accept.add_argument("task_id", help="任务ID，如 q003")
    p_accept.add_argument("--force", action="store_true", help="强制覆盖当前任务（危险，仅GM排错用）")

    p_complete = sub.add_parser("complete", help="结算任务")
    p_complete.add_argument("rating", choices=["fail","partial","success","great","legend"])

    sub.add_parser("queue", help="查看任务队列")
    sub.add_parser("next", help="推进队列：完成当前任务后激活下一个")

    p_grow = sub.add_parser("grow", help="随从系数成长")
    p_grow.add_argument("coef", help="系数缩写")
    p_grow.add_argument("amount", type=float, help="成长量")

    p_bond = sub.add_parser("bond", help="信赖/忠诚度提升")
    p_bond.add_argument("amount", type=int, help="忠诚度提升量")

    sub.add_parser("shop", help="商店列表")

    p_buy = sub.add_parser("buy", help="购买物品")
    p_buy.add_argument("item_id", help="物品ID")

    p_gift = sub.add_parser("gift", help="送礼物")
    p_gift.add_argument("item_id", help="礼物ID")

    sub.add_parser("gear", help="装备栏：列出检定道具")

    p_use = sub.add_parser("use", help="使用消耗品")
    p_use.add_argument("item_name", help="消耗品名称")

    sub.add_parser("intel", help="情报等级")

    # 辅助系统命令
    p_train = sub.add_parser("train", help="训练系统：查看场景表或计算成长")
    p_train.add_argument("coef", nargs="?", default=None, help="系数缩写（可选）")
    p_train.add_argument("rating", nargs="?", default=None, help="评级（可选）")
    p_train.add_argument("--list", dest="list_scenes", action="store_true", help="列出所有训练场景")

    p_dc_hint = sub.add_parser("dc-hint", help="薇儿式难度暗示")
    p_dc_hint.add_argument("dc", type=int, help="DC数值")

    sub.add_parser("systems", help="系统参考摘要（锻炼/亲密/追踪）")

    sub.add_parser("intimacy", help="查看亲密状态")

    p_intimacy_event = sub.add_parser("intimacy-event", help="记录亲密事件方向")
    p_intimacy_event.add_argument("--physical", required=True, choices=["yes", "no"],
                                   help="是否发生肉体亲密：yes / no")
    p_intimacy_event.add_argument("--disclosed", required=True, choices=["yes", "no"],
                                   help="是否分享穿越前经历：yes / no")

    sub.add_parser("save", help="存档")
    p_load = sub.add_parser("load", help="读档")
    p_load.add_argument("file", help="存档文件名")
    sub.add_parser("new", help="新游戏")
    sub.add_parser("luck", help="纯运气骰——无修正无系数，用于大失败后的命运裁定")

    p_log = sub.add_parser("log", help="追加叙事事件")
    p_log.add_argument("text", help="事件描述（一句话）")

    # ── v2.2 场景状态机命令 ──
    sub.add_parser("scene-state", help="场景状态: 查看当前状态和允许的转换")

    p_ss_set = sub.add_parser("scene-state-set", aliases=["ss-set"], help="场景状态: 切换状态")
    p_ss_set.add_argument("state", help="目标状态 BASE/MISSION/EXPLORE/COMBAT")
    p_ss_set.add_argument("--rating", default=None, choices=["fail","partial","success","great","legend"],
                          help="任务评级（EXPLORE→BASE 时使用）")

    sub.add_parser("scene-state-transition", aliases=["ss-trans"], help="场景状态: 查看最近转换")

    p_area = sub.add_parser("area", help="区域: 进入区域")
    p_area.add_argument("area_id", help="区域ID")

    sub.add_parser("area-list", aliases=["areas"], help="区域: 列出相邻区域")

    p_clue_d = sub.add_parser("clue-discover", aliases=["cdisc"], help="线索: 记录发现")
    p_clue_d.add_argument("clue_id", help="线索ID")

    p_clue_a = sub.add_parser("clue-analyze", aliases=["canalyze"], help="线索: 分析")
    p_clue_a.add_argument("clue_id", help="线索ID")

    sub.add_parser("clue-list", aliases=["clues"], help="线索: 列出已发现/已分析")

    p_cs = sub.add_parser("combat-state", aliases=["cstate"], help="战斗状态: 管理")
    p_cs.add_argument("action", nargs="?", default="show",
                      choices=["init", "next", "end", "show"])
    p_cs.add_argument("--enemies", default=None, help="敌人名称，逗号分隔（init时）")
    p_cs.add_argument("--allies", default=None, help="盟友名称，逗号分隔（init时）")

    p_ma = sub.add_parser("mission-archive", aliases=["marchive"], help="任务归档: 管理")
    p_ma.add_argument("archive_action", help="list / add / show")
    p_ma.add_argument("archive_id", nargs="?", default=None, help="任务ID（show时）")
    p_ma.add_argument("--summary", default="", help="任务摘要（add时）")
    p_ma.add_argument("--rating", default=None, help="任务评级（add时，可选）")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    # 预加载配置以验证本剧本配置存在
    try:
        cfg()
    except SystemExit:
        sys.exit(1)

    cmds = {
        "roll": cmd_roll, "weapon": cmd_weapon, "weapons": cmd_weapon_list,
        "actor": cmd_actor,
        "faction": cmd_faction, "factions": cmd_faction_list, "special": cmd_special,
        "combat-dv": cmd_combat_dv, "cdv": cmd_combat_dv,
        "combat-react": cmd_combat_react, "creact": cmd_combat_react,
        "combat-attack": cmd_combat_attack, "catk": cmd_combat_attack,
        "combat-reload": cmd_combat_reload, "creload": cmd_combat_reload,
        "combat-bodypart": cmd_combat_bodypart, "cbp": cmd_combat_bodypart,
        "stress": cmd_stress,
        "check": cmd_check, "status": cmd_status,
        "scene": cmd_scene, "missions": cmd_missions, "accept": cmd_accept,
        "complete": cmd_complete, "grow": cmd_grow, "bond": cmd_bond,
        "shop": cmd_shop, "buy": cmd_buy, "gift": cmd_gift,
        "gear": cmd_gear, "use": cmd_use_item,
        "intel": cmd_intel, "train": cmd_train, "dc-hint": cmd_dc_hint,
        "systems": cmd_systems,
        "intimacy": cmd_intimacy,
        "intimacy-event": cmd_intimacy_event,
        "save": cmd_save, "load": cmd_load,
        "new": cmd_new, "log": cmd_log, "luck": cmd_luck,
        "queue": cmd_queue, "next": cmd_next,
        # v2.2 场景状态机
        "scene-state": cmd_scene_state,
        "scene-state-set": cmd_scene_state_set, "ss-set": cmd_scene_state_set,
        "scene-state-transition": cmd_scene_state_transition, "ss-trans": cmd_scene_state_transition,
        "area": cmd_area, "area-list": cmd_area_list, "areas": cmd_area_list,
        "clue-discover": cmd_clue_discover, "cdisc": cmd_clue_discover,
        "clue-analyze": cmd_clue_analyze, "canalyze": cmd_clue_analyze,
        "clue-list": cmd_clue_list, "clues": cmd_clue_list,
        "combat-state": cmd_combat_state, "cstate": cmd_combat_state,
        "mission-archive": cmd_mission_archive, "marchive": cmd_mission_archive,
    }
    cmds[args.command](args)
