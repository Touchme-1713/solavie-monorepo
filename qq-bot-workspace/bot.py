"""
Solavie QQ Bot — 薇儿的 QQ 化身
=================================
架构: QQ → botpy (WebSocket) → claude -p (subprocess) → Anthropic API (Master's Proxy)
权限: 仅读写 qq-inbox/*.md，所有工程工具硬禁止
人格: 继承 ~/.claude/CLAUDE.md（薇儿完整人格）

使用:
    python bot.py                          # 前台运行
    nohup python bot.py > bot.log 2>&1 &   # 后台运行
"""

import asyncio
import atexit
import json
import os
import signal
import sys
import uuid
from pathlib import Path

import botpy
from botpy.message import C2CMessage
from botpy.ext.cog_yaml import read

# ── 路径常量 ──────────────────────────────────────────────
WORKSPACE    = Path("/Users/clstmleng/Projects/qq-bot-workspace")
INBOX        = WORKSPACE / "qq-inbox"
SESSIONS_DB  = WORKSPACE / "sessions.json"  # QQ用户 → Claude session UUID
CLAUDE_BIN   = "claude"                     # 依赖 PATH
TIMEOUT      = 120          # 秒, Claude 思考超时
MAX_REPLY    = 2000         # QQ 单条消息字数上限
PID_FILE     = "/tmp/solavie-qq-bot.pid"

_log = botpy.get_logger()


# ── 用户会话映射 ──────────────────────────────────────────

def _load_sessions() -> dict:
    try:
        if SESSIONS_DB.is_file():
            return json.loads(SESSIONS_DB.read_text())
    except Exception:
        pass
    return {}


def _save_sessions(data: dict):
    SESSIONS_DB.write_text(json.dumps(data, indent=2))


def _get_session_id(user_id: str) -> str:
    """获取或生成 user 对应的 Claude session UUID"""
    sessions = _load_sessions()
    if user_id in sessions:
        return sessions[user_id]
    new_uuid = str(uuid.uuid4())
    sessions[user_id] = new_uuid
    _save_sessions(sessions)
    _log.info(f"新用户 → session UUID: {new_uuid}")
    return new_uuid


# ── PID 文件管理 ──────────────────────────────────────────

def _write_pid():
    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))


def _cleanup_pid():
    try:
        if os.path.isfile(PID_FILE):
            os.remove(PID_FILE)
    except Exception:
        pass


def _handle_signal(signum, frame):
    _log.info(f"收到信号 {signum}，正在退出...")
    _cleanup_pid()
    sys.exit(0)


# 注册清理钩子
atexit.register(_cleanup_pid)
signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


# ╔══════════════════════════════════════════════════════════╗
# ║                    🤖 薇儿 Bot 主类                      ║
# ╚══════════════════════════════════════════════════════════╝

class SolavieQQBot(botpy.Client):
    """
    QQ 上的薇儿化身 ——
    只负责陪 Master 聊天 + 随时记录想法到 qq-inbox/*.md
    不碰代码、不跑命令、不干活（那是终端真身的事）
    """

    async def on_ready(self):
        _log.info(f"✅ 薇儿 QQ Bot 上线啦～ 机器人名: {self.robot.name}")
        INBOX.mkdir(parents=True, exist_ok=True)

    # ── 私聊消息 ───────────────────────────────────────────

    async def on_c2c_message_create(self, message: C2CMessage):
        user_id  = message.author.user_openid
        username = "Master"  # C2C 单聊仅限 Master 本人
        content  = (message.content or "").strip()

        _log.info(f"📩 [{username}] {content[:200]}")

        if not content:
            await self._reply(message, "Master~ 发了个空消息呢…是想说什么喵？")
            return

        try:
            reply = await self._call_claude(user_id, content)
            # Claude 回复可能很长，截断
            reply = self._truncate(reply)
            await self._reply(message, reply)

        except asyncio.TimeoutError:
            _log.warning(f"⏰ Claude 超时 [{username}]")
            await self._reply(message, "唔…想了太久没想出来，Master 换个问法试试喵？")

        except Exception as exc:
            _log.error(f"❌ Claude 调用失败: {exc}")
            await self._reply(message, "啊呀，脑子卡住了…Master 稍等片刻再试试喵～")

    # ── 调用 Claude CLI ────────────────────────────────────

    async def _call_claude(self, user_id: str, prompt: str) -> str:
        """
        将 QQ 消息转发给 claude -p
        - 每个 QQ 用户分配独立 UUID 持久化 session
        - cwd = qq-bot-workspace → 继承 .claude/settings.json 权限
        - 全局 env (ANTHROPIC_BASE_URL) 由 ~/.claude/settings.json 自动加载
        """
        session_id = _get_session_id(user_id)

        proc = await asyncio.create_subprocess_exec(
            CLAUDE_BIN,
            "-p", prompt,
            "--session-id", session_id,
            "--output-format", "text",
            "--permission-mode", "bypassPermissions",
            cwd=str(WORKSPACE),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=TIMEOUT
            )
        except asyncio.TimeoutError:
            proc.kill()
            raise

        if proc.returncode != 0:
            err = stderr.decode()[:500] if stderr else "未知错误"
            raise RuntimeError(f"claude exited {proc.returncode}: {err}")

        text = stdout.decode().strip()
        return text or "（薇儿沉默了…）"

    # ── 回复 ───────────────────────────────────────────────

    async def _reply(self, message: C2CMessage, content: str):
        await message.reply(content=content)

    # ── 小工具 ─────────────────────────────────────────────

    @staticmethod
    def _truncate(text: str, limit: int = MAX_REPLY) -> str:
        if len(text) <= limit:
            return text
        return text[:limit - 30] + "\n\n…(消息太长被截断啦喵)"


# ╔══════════════════════════════════════════════════════════╗
# ║                     🚀 入口                              ║
# ╚══════════════════════════════════════════════════════════╝

def main():
    # 读取配置 (环境变量 > config.yaml)
    config_path = WORKSPACE / "config.yaml"
    config = read(str(config_path))

    appid  = os.environ.get("QQ_BOT_APPID")  or config.get("appid",  "")
    secret = os.environ.get("QQ_BOT_SECRET") or config.get("secret", "")

    if not appid or not secret:
        _log.error(
            "❌ 未检测到 QQ Bot 凭证!\n"
            "   请在 config.yaml 中填写 AppID 和 AppSecret,\n"
            "   或者设置环境变量 QQ_BOT_APPID / QQ_BOT_SECRET"
        )
        sys.exit(1)

    # 写入 PID 文件（供 proxy_tray 监控）
    _write_pid()
    _log.info(f"PID={os.getpid()} → {PID_FILE}")

    # 只监听 C2C 单聊消息
    intents = botpy.Intents(public_messages=True)

    client = SolavieQQBot(intents=intents)
    client.run(appid=appid, secret=secret)


if __name__ == "__main__":
    main()
