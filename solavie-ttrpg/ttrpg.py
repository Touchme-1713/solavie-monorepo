#!/usr/bin/env python3
"""
ttrpg.py — 🎲 TTRPG 引擎 · 兼容路由入口

每个剧本有独立的引擎副本。本脚本作为便捷入口，将命令转发到指定剧本。

用法:
  python ttrpg.py <剧本名> <子命令...>
  python ttrpg.py flower-crown scene
  python ttrpg.py lunar-prequel check WIS 13 --solo

可用剧本:
  - flower-crown     🎀 花冠与火铳
  - lunar-prequel    🔥 灰烬纪元
  - solavie-walk     ☕ 索拉维尔独行
"""
import sys
import os
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
VALID_CAMPAIGNS = ["flower-crown", "lunar-prequel", "solavie-walk"]


def main():
    if len(sys.argv) < 2:
        print("用法: python ttrpg.py <剧本名> <子命令...>")
        print(f"可用剧本: {', '.join(VALID_CAMPAIGNS)}")
        print("或直接进入剧本目录运行: cd lunar-prequel && python ttrpg.py scene")
        sys.exit(1)

    campaign = sys.argv[1]

    # 如果是已知剧本名，转发到剧本本地引擎
    if campaign in VALID_CAMPAIGNS:
        campaign_dir = SCRIPT_DIR / campaign
        engine_path = campaign_dir / "ttrpg.py"
        if not engine_path.exists():
            print(f"❌ 剧本引擎不存在: {engine_path}")
            sys.exit(1)

        # 构建命令：cd 到剧本目录 + 运行本地引擎 + 转发剩余参数
        args = sys.argv[2:]
        cmd = [sys.executable, str(engine_path)] + args
        os.chdir(str(campaign_dir))
        os.execv(sys.executable, cmd)
    else:
        # 未知参数：可能是旧版 --campaign 用法
        print(f"❌ 未知剧本: {campaign}")
        print(f"   可用剧本: {', '.join(VALID_CAMPAIGNS)}")
        print(f"   用法: python ttrpg.py <剧本名> <子命令...>")
        sys.exit(1)


if __name__ == "__main__":
    main()
