"""
🐱 小索仪表盘 GUI 主应用
CustomTkinter 桌面窗口，左栏像素动画 + 右栏系统监控，虚线贯穿分隔。
"""

from __future__ import annotations

import subprocess
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
import psutil
from PIL import Image, ImageTk
from tkinter import Canvas

from config import Config
from state import StateDetector

# ── 主题 ────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


class CatgirlDashboardApp:
    """仪表盘主窗口"""

    def __init__(self) -> None:
        self.cfg = Config()
        self.detector = StateDetector()

        # ── 运行时状态 ──
        self.current_state: str = self.cfg.DEFAULT_STATE
        self.anim_frame: int = 1
        self.anim_dir: str = "forward"
        self._catgirl_tk: ImageTk.PhotoImage | None = None  # 防止 GC 回收

        self._build_window()
        self._build_ui()

        # 启动定时循环
        self.window.after(800, self._tick_monitor)
        self.window.after(800, self._tick_animation)

    # ══════════════════════════════════════════════════════════════════════
    #  UI 构建
    # ══════════════════════════════════════════════════════════════════════

    def _build_window(self) -> None:
        self.window = ctk.CTk()
        self.window.title("🐱 小索仪表盘")
        self.window.geometry(
            f"{self.cfg.WINDOW_WIDTH}x{self.cfg.WINDOW_HEIGHT}"
        )
        self.window.minsize(
            self.cfg.WINDOW_MIN_WIDTH, self.cfg.WINDOW_MIN_HEIGHT
        )
        self.window.attributes("-topmost", True)

    def _build_ui(self) -> None:
        """创建三列布局：左栏（catgirl）｜虚线分隔｜右栏（监控）"""
        sep_w = self.cfg.SEP_WIDTH

        # ── 主容器 ──
        self.root = ctk.CTkFrame(self.window, fg_color="transparent")
        self.root.pack(fill="both", expand=True, padx=8, pady=8)

        self.root.grid_columnconfigure(0, weight=382)   # 左栏 0.382
        self.root.grid_columnconfigure(1, weight=0)     # 分隔栏（固定宽度）
        self.root.grid_columnconfigure(2, weight=618)   # 右栏 0.618
        self.root.grid_rowconfigure(0, weight=1)

        # ── 左栏：猫娘像素画 ──
        self.left_panel = ctk.CTkFrame(self.root)
        self.left_panel.grid(row=0, column=0, sticky="nsew")

        self.catgirl_label = ctk.CTkLabel(
            self.left_panel,
            text="",
            font=ctk.CTkFont(family="Courier", size=13),
            justify="center",
        )
        self.catgirl_label.pack(expand=True, fill="both", padx=5, pady=5)

        # ── 中间：虚线分隔栏 ──
        self.sep_frame = ctk.CTkFrame(self.root, width=sep_w)
        self.sep_frame.grid(row=0, column=1, sticky="ns", padx=2)
        self.sep_frame.grid_propagate(False)

        self.sep_canvas = Canvas(
            self.sep_frame,
            width=sep_w,
            highlightthickness=0,
        )
        self.sep_canvas.pack(fill="both", expand=True)

        # ── 右栏：系统监控 ──
        self.right_panel = ctk.CTkFrame(self.root)
        self.right_panel.grid(row=0, column=2, sticky="nsew")

        self._monitor_labels: dict[str, ctk.CTkLabel] = {}
        for name in self.cfg.WIDGET_ORDER:
            row = ctk.CTkFrame(self.right_panel, fg_color="transparent")
            row.pack(fill="x", pady=3, padx=8)
            lbl = ctk.CTkLabel(row, text="…", anchor="w", justify="left")
            lbl.pack(fill="x")
            self._monitor_labels[name] = lbl

    # ══════════════════════════════════════════════════════════════════════
    #  虚线分隔栏绘制
    # ══════════════════════════════════════════════════════════════════════

    def _redraw_sep(self) -> None:
        """在 Canvas 上画出垂直虚线（贯穿全高）"""
        self.sep_canvas.delete("all")
        h = self.sep_canvas.winfo_height()
        w = self.sep_canvas.winfo_width()
        if h < 2 or w < 2:
            return

        # 背景色跟随主题
        try:
            fg = self.sep_frame.cget("fg_color")
            if isinstance(fg, tuple):
                fg = fg[1]  # dark mode
            self.sep_canvas.configure(bg=fg)
        except Exception:
            pass

        x = w // 2
        dash, gap = 4, 3
        y = 0
        while y < h:
            y2 = min(y + dash, h)
            self.sep_canvas.create_line(x, y, x, y2, fill="#555555", width=2)
            y += dash + gap

    # ══════════════════════════════════════════════════════════════════════
    #  定时循环
    # ══════════════════════════════════════════════════════════════════════

    def _tick_monitor(self) -> None:
        """每秒：检测状态、刷新监控文字、重绘虚线"""
        self.current_state = self.detector.detect()
        self._refresh_monitor()
        self._redraw_sep()
        self.window.after(1000, self._tick_monitor)

    def _tick_animation(self) -> None:
        """按当前状态的速度：推进动画帧并刷新猫娘显示"""
        self.anim_frame, self.anim_dir = self._next_frame(self.current_state)
        self._refresh_catgirl(self.current_state)
        speed = self.cfg.ANIM_CONFIG.get(
            self.current_state, self.cfg.ANIM_CONFIG["idle"]
        )["speed"]
        self.window.after(int(speed * 1000), self._tick_animation)

    # ══════════════════════════════════════════════════════════════════════
    #  帧计算
    # ══════════════════════════════════════════════════════════════════════

    def _next_frame(self, state: str) -> tuple[int, str]:
        """计算下一帧编号和方向"""
        anim = self.cfg.ANIM_CONFIG.get(state, self.cfg.ANIM_CONFIG["idle"])
        count = anim["frames"]
        mode = anim["mode"]

        if mode == "ping-pong":
            if self.anim_dir == "forward":
                if self.anim_frame >= count:
                    return self.anim_frame - 1, "backward"
                return self.anim_frame + 1, "forward"
            else:
                if self.anim_frame <= 1:
                    return self.anim_frame + 1, "forward"
                return self.anim_frame - 1, "backward"
        else:  # loop
            return (self.anim_frame % count) + 1, "forward"

    # ══════════════════════════════════════════════════════════════════════
    #  猫娘渲染
    # ══════════════════════════════════════════════════════════════════════

    def _refresh_catgirl(self, state: str) -> None:
        """加载 PNG 帧，无图时显示📥待传入"""
        path: Path = (
            self.cfg.FRAME_DIR / state / f"{self.anim_frame:02d}.png"
        )
        if path.is_file():
            try:
                img = Image.open(path)
                pw = max(self.left_panel.winfo_width() - 20, 50)
                ph = max(self.left_panel.winfo_height() - 20, 50)

                if img.width > 0 and img.height > 0:
                    ratio = img.width / img.height
                    tw, th = pw, int(pw / ratio)
                    if th > ph:
                        th = ph
                        tw = int(th * ratio)
                    resized = img.resize(
                        (tw, th), Image.Resampling.NEAREST
                    )
                    self._catgirl_tk = ImageTk.PhotoImage(resized)
                    self.catgirl_label.configure(
                        image=self._catgirl_tk, text=""
                    )
                    return
            except Exception:
                pass

        # 文字 fallback（显示运行状态，确认 GUI 已启动）
        status = self.cfg.STATUS_TEXT.get(state, "")
        fallback = (
            "🐱 小索仪表盘\n"
            "─────────────\n"
            f" {status}\n"
            "\n"
            "📥 将像素帧 PNG\n"
            "   放入 frames/ 目录\n"
            "   即可显示动画"
        )
        self.catgirl_label.configure(image="", text=fallback)

    # ══════════════════════════════════════════════════════════════════════
    #  监控渲染
    # ══════════════════════════════════════════════════════════════════════

    def _refresh_monitor(self) -> None:
        """刷新右侧所有监控组件"""
        cpu = psutil.cpu_percent(interval=0)
        mem = psutil.virtual_memory().percent

        branch = self._get_git_branch()
        now = datetime.now().strftime("%H:%M:%S")

        bt = self.cfg.BAR_TOTAL
        cpu_bar = (
            self.cfg.BAR_FILL * int(cpu * bt / 100)
            + self.cfg.BAR_EMPTY * (bt - int(cpu * bt / 100))
        )
        mem_bar = (
            self.cfg.BAR_FILL * int(mem * bt / 100)
            + self.cfg.BAR_EMPTY * (bt - int(mem * bt / 100))
        )

        texts = {
            "cpu":      f"CPU  {cpu_bar}  {cpu}%",
            "mem":      f"MEM  {mem_bar}  {mem}%",
            "state":    f"STA  {self.cfg.STATUS_TEXT.get(self.current_state, '❓ 未知')}",
            "gitclock": f"GIT  🌿 {branch}  🕐{now}",
        }

        for name, lbl in self._monitor_labels.items():
            lbl.configure(text=texts.get(name, f"{name}: …"))

    @staticmethod
    def _get_git_branch() -> str:
        """获取当前 git 分支名"""
        try:
            r = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True, text=True,
                cwd=Config.PROJECT_ROOT, timeout=2,
            )
            return r.stdout.strip() or "-"
        except Exception:
            return "-"

    # ══════════════════════════════════════════════════════════════════════
    #  启动
    # ══════════════════════════════════════════════════════════════════════

    def run(self) -> None:
        self.window.mainloop()
