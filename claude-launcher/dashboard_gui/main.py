#!/usr/bin/env python3
"""
🐱 小索仪表盘 GUI — 启动入口

用法:
    python dashboard_gui/main.py          # 正常运行
    python dashboard_gui/main.py --nohide  # 窗口不置顶
"""

from __future__ import annotations

import sys

# 将项目根目录加入模块搜索路径
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import CatgirlDashboardApp


def main() -> None:
    app = CatgirlDashboardApp()

    # 可选：关闭置顶
    if "--nohide" in sys.argv:
        app.window.attributes("-topmost", False)

    app.run()


if __name__ == "__main__":
    main()
