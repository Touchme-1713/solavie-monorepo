#!/usr/bin/env python3
"""
ttrpg.py — ☕ 索拉维尔独行支线 · 引擎入口

复用 lunar-prequel 全部引擎模块，仅使用独立配置和存档。
不复制任何 .py 文件。
"""
import sys
from pathlib import Path

MY_DIR = Path(__file__).parent
ENGINE_DIR = MY_DIR.parent / "lunar-prequel"
sys.path.insert(0, str(ENGINE_DIR))

# 覆写 SCRIPT_DIR，让引擎从本目录读取 config.json 和 sessions/
import core.state
core.state.SCRIPT_DIR = MY_DIR

import cli.scene_state
cli.scene_state._SCRIPT_DIR = MY_DIR

from cli.main import main

if __name__ == "__main__":
    main()
