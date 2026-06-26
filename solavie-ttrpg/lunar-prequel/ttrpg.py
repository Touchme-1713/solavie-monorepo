#!/usr/bin/env python3
"""
ttrpg.py — 🎲 灰烬纪元 · TTRPG 引擎 v2.3

纯 CLI 工具，不调 API，不生成叙事。
D10 检定 / 战斗结算 / 压力管理 / 状态持久化 / 场景状态机。

模块结构:
  core/      — 逻辑层：骰核 / 结算 / 状态 / 亲密
  cli/       — 命令层：argparse 包装 → 所有 cmd_* 函数
  combat/    — 战斗结算链
  weapons/   — 武器模板 + 弹药
  factions/  — 阵营数据
  stress/    — 压力管理
  config/    — 区域/线索 JSON

用法:
  python ttrpg.py scene
  python ttrpg.py check DEX 15 SHOOT:手枪
  python ttrpg.py scene-state
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cli.main import main

if __name__ == "__main__":
    main()
