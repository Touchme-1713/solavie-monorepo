"""
🐱 小索仪表盘 GUI 全局配置
"""

from pathlib import Path

# ── 工程根目录 ──────────────────────────────────────────────────────────
# dashboard_gui/ 的父目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Config:
    """GUI 仪表盘的全部配置项"""

    # ── 路径 ────────────────────────────────────────────────────────
    PROJECT_ROOT = PROJECT_ROOT
    FRAME_DIR = PROJECT_ROOT / "dashboard" / "frames"

    # ── 窗口 ────────────────────────────────────────────────────────
    WINDOW_WIDTH = 660          # 初始窗口宽度
    WINDOW_HEIGHT = 240         # 初始窗口高度
    WINDOW_MIN_WIDTH = 400      # 最小宽度
    WINDOW_MIN_HEIGHT = 150     # 最小高度

    # ── 布局 — 黄金比例 0.382:0.618 ──────────────────────────────
    LAYOUT_LEFT_RATIO = 0.382
    SEP_WIDTH = 4               # 虚线分隔栏宽度（像素）

    # ── 右侧监控组件 ────────────────────────────────────────────────
    WIDGET_ORDER = ("cpu", "mem", "state", "gitclock")

    # ── 进度条样式 ──────────────────────────────────────────────────
    BAR_TOTAL = 10
    BAR_FILL = "█"
    BAR_EMPTY = "░"

    # ── 状态检测 ────────────────────────────────────────────────────
    CLAUDE_SESSION_DIR = Path.home() / ".claude" / "sessions"
    STATE_SIGNAL_FILE = "/tmp/claude-catgirl-state"
    DEFAULT_STATE = "idle"

    # ── 动画配置（与 config.sh 中的 ANIM_CONFIG 一致） ───────────────
    ANIM_CONFIG = {
        "idle":     {"frames": 3, "speed": 2.0, "mode": "ping-pong"},
        "thinking": {"frames": 4, "speed": 0.5, "mode": "ping-pong"},
        "working":  {"frames": 2, "speed": 0.5, "mode": "loop"},
        "waiting":  {"frames": 2, "speed": 0.8, "mode": "ping-pong"},
    }

    # ── 文字 fallback（当没有 PNG 帧时显示的猫娘 ASCII 画） ──────────
    TEXT_FALLBACK = {
        "idle": (
            "    /\\_/\\  \n"
            "   ( ｡-｡)  \n"
            "   (  )つ  \n"
            "    U U   "
        ),
        "thinking": (
            "    /\\_/\\  \n"
            "   (｡´∀｀)  \n"
            "   (  )つ~ \n"
            "    U U🔔 "
        ),
        "working": (
            "    /\\_/\\  \n"
            "   (｡･ω･｡)ﾉ\n"
            "   (  )つ🎹\n"
            "    U U   "
        ),
        "waiting": (
            "    /\\_/\\  \n"
            "   (｡´?｀)  \n"
            "   (  )つ  \n"
            "   ＵＵ❓ "
        ),
    }

    # ── 状态提示文本 ────────────────────────────────────────────────
    STATUS_TEXT = {
        "idle":     "💤 待机中...",
        "thinking": "🤔 思考中...",
        "working":  "🔧 工作中...",
        "waiting":  "⏳ 等待确认",
    }
