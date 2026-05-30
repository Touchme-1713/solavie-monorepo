"""
🔍 Claude Code 运行状态检测模块
逻辑与 dashboard.sh 中的 detect_state() 保持一致。
"""

import json
import os
import subprocess
from pathlib import Path

from config import Config


class StateDetector:
    """检测 Claude Code 当前运行状态"""

    def __init__(self) -> None:
        self.cfg = Config()

    # ── 公开接口 ──────────────────────────────────────────────────────────

    def detect(self) -> str:
        """返回当前状态: idle | thinking | working | waiting"""
        # 优先级 1: 钩子信号文件（最准确）
        signal = self._read_signal_file()
        if signal in ("thinking", "working", "waiting", "idle"):
            return signal

        # 优先级 2: Claude session JSON 文件
        status = self._read_session_status()
        if status == "busy":
            # 优先级 3: 检查 Claude 进程 CPU 来区分 thinking/working
            cpu = self._get_claude_cpu()
            return "thinking" if cpu > 30 else "working"
        elif status:
            return "idle"

        return self.cfg.DEFAULT_STATE

    # ── 内部实现 ──────────────────────────────────────────────────────────

    def _read_signal_file(self) -> str:
        """读取 /tmp/claude-catgirl-state 信号文件"""
        try:
            p = Path(self.cfg.STATE_SIGNAL_FILE)
            if p.exists():
                return p.read_text().strip()
        except Exception:
            pass
        return ""

    def _read_session_status(self) -> str:
        """读取最近的 Claude session JSON 的 status 字段"""
        try:
            d = self.cfg.CLAUDE_SESSION_DIR
            if not d.is_dir():
                return ""
            jsons = sorted(d.glob("*.json"), key=os.path.getmtime, reverse=True)
            if not jsons:
                return ""
            data = json.loads(jsons[0].read_text())
            return data.get("status", "")
        except Exception:
            pass
        return ""

    def _get_claude_cpu(self) -> int:
        """获取 Claude 主进程的 CPU 使用率（取整）"""
        try:
            r = subprocess.run(
                ["pgrep", "-f", "claude"],
                capture_output=True, text=True, timeout=2,
            )
            pids = r.stdout.strip().split()
            if not pids:
                return 0
            r = subprocess.run(
                ["ps", "-p", pids[0], "-o", "%cpu="],
                capture_output=True, text=True, timeout=2,
            )
            raw = r.stdout.strip()
            return int(float(raw)) if raw else 0
        except Exception:
            return 0
