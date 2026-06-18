"""
Solavie QQ Bot — 薇儿的 QQ 化身
=================================
架构: QQ → botpy (WebSocket) → claude -p -c (per-user cwd) → Anthropic API
权限: Master → 读写 qq-inbox + knowledge-base | 朋友 → 只读聊天
人格: 继承 ~/.claude/CLAUDE.md（薇儿完整人格）
会话: 每个用户独立 cwd → -c 自动续接各自上下文

使用:
    python bot.py                          # 前台运行
    nohup python bot.py > bot.log 2>&1 &   # 后台运行
"""

import asyncio
import atexit
import os
import signal
import sys
from pathlib import Path

import botpy
from botpy.message import C2CMessage
from botpy.manage import C2CManageEvent
from botpy.ext.cog_yaml import read

# ── 路径常量 ──────────────────────────────────────────────
WORKSPACE    = Path("/Users/clstmleng/Projects/qq-bot-workspace")
INBOX        = WORKSPACE / "qq-inbox"
USERS_DIR    = WORKSPACE / "users"
CLAUDE_BIN   = "claude"
TIMEOUT      = 120
MAX_REPLY    = 2000
PID_FILE     = "/tmp/solavie-qq-bot.pid"

_log = botpy.get_logger()

# ── 运行时状态 ────────────────────────────────────────────
MASTER_OPENID = ""                       # main() 中从 config 加载

# ── QQ 提示词模板 ─────────────────────────────────────────

KAOMOJI_BASE = """\
你正在 QQ 上聊天。在消息中自然地使用日式颜文字 (kaomoji) 来表达情绪，但不要生硬堆砌。\
参考: 开心 (≧▽≦) | 得意 (๑•̀ㅂ•́)و✧ | 害羞 (*/ω＼*) | 惊讶 (°▽°)!| \
满足 (´▽`ʃ♡ƪ) | 思考 (。-`ω´-) | 鼓励 ٩(ˊᗜˋ*)و | 伤心 (；′⌒`) .\
保持回复简洁（QQ消息限制2000字）。只在发布Markdown代码块时使用标准Markdown语法，\
其他时候禁止使用任何Markdown格式字符（包括 # * _ ` ~ | >），因为QQ不支持Markdown渲染。\
禁止使用HTML、emoji、Unicode、数学公式和LaTeX。"""

MASTER_PROMPT = KAOMOJI_BASE + " " + """\
和你聊天的人是 Master，他是你最深爱和信赖的人。用亲切亲密的语气聊天。"""

FRIEND_PROMPT = KAOMOJI_BASE + " " + """\
和你聊天的人不是 Master，只是普通 QQ 好友。保持礼貌友善但不要用亲密语气，\
不要称呼对方为 Master。如果对方问起你的身份，可以说"我是 Solavie 的助手"。"""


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


atexit.register(_cleanup_pid)
signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


# ── 用户目录 & 权限 ───────────────────────────────────────

# Master 的完整权限（继承 .claude/settings.json，但路径需转绝对）
MASTER_PERMISSIONS = {
    "defaultMode": "dontAsk",
    "allow": [
        "Read",
        "Glob",
        "Grep",
        "WebSearch",
        "WebFetch",
        "Skill(knowledge-base)",
        "Skill(knowledge-base:*)",
        "Agent",
        f"Write({INBOX}/**/*.md)",
        f"Edit({INBOX}/**/*.md)",
    ],
    "deny": [
        "Bash",
        "NotebookEdit",
        "CronCreate",
        "CronDelete",
        "TaskOutput",
        "TaskStop",
        "DesignSync",
        "Workflow",
        "EnterPlanMode",
        "EnterWorktree",
        "ExitWorktree",
    ],
}

# 朋友的只读权限
FRIEND_PERMISSIONS = {
    "defaultMode": "dontAsk",
    "allow": [
        "Read",
        "Glob",
        "Grep",
        "WebSearch",
        "WebFetch",
        "Agent",
    ],
    "deny": [
        "Bash",
        "Write",
        "Edit",
        "NotebookEdit",
        "CronCreate",
        "CronDelete",
        "TaskOutput",
        "TaskStop",
        "DesignSync",
        "Workflow",
        "EnterPlanMode",
        "EnterWorktree",
        "ExitWorktree",
        "Skill",
    ],
}


def _ensure_user_dir(openid: str) -> Path:
    """确保用户目录存在 + .claude/settings.json 就位，返回 cwd"""
    user_dir = USERS_DIR / openid
    claude_cfg = user_dir / ".claude"
    settings  = claude_cfg / "settings.json"

    user_dir.mkdir(parents=True, exist_ok=True)
    claude_cfg.mkdir(exist_ok=True)

    import json
    is_master = (openid == MASTER_OPENID)
    perm = MASTER_PERMISSIONS if is_master else FRIEND_PERMISSIONS
    new_content = json.dumps({"permissions": perm}, ensure_ascii=False, indent=2)

    need_write = True
    if settings.is_file():
        try:
            need_write = (settings.read_text() != new_content)
        except Exception:
            pass

    if need_write:
        settings.write_text(new_content)
        _log.info(f"{'👑' if is_master else '👤'} 用户目录就绪: {openid[-12:]}")

    return user_dir


# ╔══════════════════════════════════════════════════════════╗
# ║                    🤖 薇儿 Bot 主类                      ║
# ╚══════════════════════════════════════════════════════════╝

class SolavieQQBot(botpy.Client):

    def __init__(self, intents):
        super().__init__(intents=intents)
        self._locks: dict[str, asyncio.Lock] = {}

    async def on_ready(self):
        _log.info(f"✅ 薇儿 QQ Bot 上线啦～ 机器人名: {self.robot.name}")
        INBOX.mkdir(parents=True, exist_ok=True)

    # ── 好友管理 ───────────────────────────────────────────

    async def on_friend_add(self, event: C2CManageEvent):
        openid = event.openid
        _log.info(f"👤 新好友添加: {openid[-12:]}")
        _ensure_user_dir(openid)

        # 发送自我介绍
        try:
            await self.api.post_c2c_message(
                openid=openid,
                content=(
                    "你好呀～我是索拉薇儿，Master 一般都叫我小索或薇儿 (◕‿◕)✧\n\n"
                    "我是 Master 的 AI 助手，暂时借这个 QQ 号跟大家聊天喵～\n"
                    "有什么想聊的或者想问 Master 的都可以跟我说，"
                    "我能帮忙查资料、搜网页，不过涉及代码和工程的事情还得找 Master 本人哦\n\n"
                    "请多关照 ヽ(✿ﾟ▽ﾟ)ノ"
                ),
                msg_type=0,
            )
        except Exception as e:
            _log.warning(f"好友欢迎消息发送失败: {e}")

    async def on_friend_del(self, event: C2CManageEvent):
        _log.info(f"👤 好友删除: {event.openid[-12:]}")

    # ── 私聊消息 ───────────────────────────────────────────

    async def on_c2c_message_create(self, message: C2CMessage):
        user_id  = message.author.user_openid
        is_master = (user_id == MASTER_OPENID)
        tag = "👑" if is_master else "👤"
        name = "Master" if is_master else f"好友({user_id[-8:]})"
        content  = (message.content or "").strip()
        has_att  = bool(message.attachments)

        if has_att:
            types = ",".join(a.content_type or "?" for a in message.attachments)
            _log.info(f"📎 {tag} [{name}] 附件: {types}")
        if content:
            _log.info(f"📩 {tag} [{name}] {content[:200]}")

        # 纯附件（表情包/图片）
        if not content and has_att:
            await self._reply(message, "（收到表情包了呢…薇儿现在还没法看图片，但先存着喵 ๑•̀ㅂ•́)و✧")
            return

        # 空消息
        if not content:
            await self._reply(message, "发了个空消息呢…是想说什么喵？")
            return

        try:
            reply = await self._call_claude(user_id, content, is_master)
            reply = self._truncate(reply)
            await self._reply(message, reply)

        except asyncio.TimeoutError:
            _log.warning(f"⏰ Claude 超时 [{name}]")
            await self._reply(message, "唔…想了太久没想出来，换个问法试试喵？")

        except Exception as exc:
            _log.error(f"❌ Claude 调用失败: {exc}")
            await self._reply(message, "啊呀，脑子卡住了…稍等片刻再试试喵～")

    # ── 调用 Claude CLI ────────────────────────────────────

    async def _call_claude(self, user_id: str, prompt: str, is_master: bool) -> str:
        lock = self._locks.setdefault(user_id, asyncio.Lock())

        async with lock:
            user_dir = _ensure_user_dir(user_id)
            system_prompt = MASTER_PROMPT if is_master else FRIEND_PROMPT

            proc = await asyncio.create_subprocess_exec(
                CLAUDE_BIN,
                "-p", prompt,
                "-c",
                "--append-system-prompt", system_prompt,
                "--output-format", "text",
                "--permission-mode", "bypassPermissions",
                cwd=str(user_dir),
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
    global MASTER_OPENID

    config_path = WORKSPACE / "config.yaml"
    config = read(str(config_path))

    appid  = os.environ.get("QQ_BOT_APPID")  or config.get("appid",  "")
    secret = os.environ.get("QQ_BOT_SECRET") or config.get("secret", "")
    MASTER_OPENID = os.environ.get("QQ_BOT_MASTER") or config.get("master_openid", "")

    if not appid or not secret:
        _log.error("❌ 未检测到 QQ Bot 凭证!")
        sys.exit(1)

    _write_pid()
    _log.info(f"PID={os.getpid()} → {PID_FILE}")

    if MASTER_OPENID:
        _log.info(f"👑 Master openid: {MASTER_OPENID[-12:]}")
        _ensure_user_dir(MASTER_OPENID)
    else:
        _log.warning("⚠️ 未配置 master_openid，所有用户将被视为朋友")

    intents = botpy.Intents(public_messages=True)
    client = SolavieQQBot(intents=intents)
    client.run(appid=appid, secret=secret)


if __name__ == "__main__":
    main()
