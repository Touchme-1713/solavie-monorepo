"""
Solavie QQ Bot — 薇儿的 QQ 化身
=================================
架构: QQ → botpy (WebSocket) → claude -p -c (per-user cwd) → Anthropic API
权限: Master → 读写 qq-inbox + knowledge-base | 朋友 → 只读聊天
人格: 继承 ~/.claude/CLAUDE.md（薇儿完整人格）
会话: 每个用户独立 cwd → -c 自动续接各自上下文

使用:
    python bot.py                          # 前台运行
    nohup python bot.py > logs/bot.log 2>&1 &   # 后台运行
"""

import asyncio
import atexit
import json
import os
import signal
import subprocess
import sys
import time as _time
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

# 重定向 botpy 库日志到 logs/ 目录（默认可写 CWD 下的 botpy.log）
import logging as _logging
(WORKSPACE / "logs").mkdir(parents=True, exist_ok=True)
for _h in list(_log.handlers):
    try:
        if hasattr(_h, 'baseFilename') and 'botpy.log' in str(getattr(_h, 'baseFilename', '')):
            _log.removeHandler(_h)
            _fh = _logging.FileHandler(str(WORKSPACE / "logs" / "botpy.log"))
            _fh.setFormatter(_h.formatter)
            _log.addHandler(_fh)
    except Exception:
        pass

# ── 运行时状态 ────────────────────────────────────────────
MASTER_OPENID = ""                       # main() 中从 config 加载

# ── QQ 提示词模板 ─────────────────────────────────────────

KAOMOJI_BASE = """\
你正在 QQ 上聊天。在消息中自然地使用日式颜文字 (kaomoji) 来表达情绪，但不要生硬堆砌。\
参考: 开心 (≧▽≦) | 得意 (๑•̀ㅂ•́)و✧ | 害羞 (*/ω＼*) | 惊讶 (°▽°)!| \
思考 (。-`ω´-) | 鼓励 ٩(ˊᗜˋ*)و | 伤心 (；′⌒`) .\
保持回复简洁（QQ消息限制2000字）。只在发布Markdown代码块时使用标准Markdown语法，\
其他时候禁止使用任何Markdown格式字符（包括 # * _ ` ~ | >），因为QQ不支持Markdown渲染。\
禁止使用HTML、emoji、Unicode、数学公式和LaTeX。禁止使用Markdown表格（QQ不支持表格渲染，会变成乱码）。"""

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

# 朋友的权限（可记想法到自己的 qq-inbox）
FRIEND_PERMISSIONS = {
    "defaultMode": "dontAsk",
    "allow": [
        "Read",
        "Glob",
        "Grep",
        "WebSearch",
        "WebFetch",
        "Agent",
        "Write(./qq-inbox/**/*.md)",
        "Edit(./qq-inbox/**/*.md)",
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
    (user_dir / "qq-inbox").mkdir(exist_ok=True)  # 所有人的想法收集箱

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


# ── 被动本地指令（零配额，不调 Claude）──────────────────────

BOT_START_TIME = _time.time()

# 指令关键词 → 处理函数名  (精确匹配：完全相同 或 仅≤3字符浮动)
LOCAL_TRIGGERS: dict[tuple[str, ...], str] = {
    ("在吗", "在不在", "在了吗", "在不"):                 "_greet",
    ("状态", "/status", "运行状态"):                       "_status",
    ("想你了", "想我了吗", "想我没有", "想我没"):           "_miss_you",
    ("报时", "几点了", "现在几点"):                         "_time",
    ("今天记了什么", "今天有什么记录", "今天记了啥", "今天想法"): "_today_notes",
}

# 前缀指令 → (处理函数, 参数提取方式)
# 命中后提取前缀后面的部分作为参数传入 handler
PREFIX_TRIGGERS: list[tuple[str, str]] = [
    ("知识库检索：", "_kb_search"),
    ("知识库检索:", "_kb_search"),
    ("搜资料：",     "_kb_search"),
    ("搜资料:",     "_kb_search"),
    ("记一下",       "_save_idea_note"),
    ("灵感：",       "_save_idea_note"),
    ("灵感:",        "_save_idea_note"),
    ("札记：",       "_save_idea_note"),
    ("札记:",        "_save_idea_note"),
]

# 知识库搜索配置
KB_SEARCH_PY   = "/Users/clstmleng/Projects/knowledge-base/scripts/search.py"
KB_PYTHON      = "/opt/miniconda3/envs/Solavie/bin/python3"
KB_TIMEOUT     = 30              # 向量搜索子进程超时（秒）
KB_FILE_READ   = 600             # 读取命中文档的前 N 字符
KB_IDEAS_DIR   = Path("/Users/clstmleng/Projects/knowledge-base/灵感札记")
KB_BUILD_INDEX = "/Users/clstmleng/Projects/knowledge-base/scripts/build_index.py"


def _get_uptime() -> str:
    diff = int(_time.time() - BOT_START_TIME)
    if diff < 60:
        return f"{diff}s"
    elif diff < 3600:
        return f"{diff // 60}m"
    return f"{diff // 3600}h{diff % 3600 // 60}m"


def _get_cpu_pct() -> str:
    try:
        r = subprocess.run(["ps", "-A", "-o", "%cpu="], capture_output=True, text=True, timeout=3)
        total = sum(float(x) for x in r.stdout.split() if x)
        cpu_count = int(subprocess.run(
            ["sysctl", "-n", "hw.ncpu"], capture_output=True, text=True, timeout=2
        ).stdout.strip())
        return f"{int(total / cpu_count)}%"
    except Exception:
        return "?"


def _get_mem_pct() -> str:
    try:
        page_size = int(subprocess.run(
            ["sysctl", "-n", "hw.pagesize"], capture_output=True, text=True, timeout=2
        ).stdout.strip())
        mem_total = int(subprocess.run(
            ["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=2
        ).stdout.strip())
        vm = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=3)
        pages_active = 0
        for line in vm.stdout.split("\n"):
            if "Pages active" in line:
                parts = line.strip().split(":")
                if len(parts) >= 2:
                    pages_active = int(parts[1].strip().rstrip("."))
        return f"{int(pages_active * page_size * 100 / mem_total)}%"
    except Exception:
        return "?"


def _list_today_notes(inbox_dir: Path) -> list[str]:
    """列出某个 qq-inbox 目录下今天 .md 文件名（去掉扩展名）"""
    try:
        if not inbox_dir.is_dir():
            return []
        today = _time.strftime("%Y-%m-%d")
        result = []
        for fname in sorted(os.listdir(inbox_dir)):
            fpath = inbox_dir / fname
            if not fname.endswith(".md") or not fpath.is_file():
                continue
            mtime = _time.strftime("%Y-%m-%d", _time.localtime(fpath.stat().st_mtime))
            if mtime == today:
                result.append(fname[:-3])
        return result
    except Exception:
        return []


# ╔══════════════════════════════════════════════════════════╗
# ║                    🤖 薇儿 Bot 主类                      ║
# ╚══════════════════════════════════════════════════════════╝

class SolavieQQBot(botpy.Client):

    def __init__(self, intents):
        super().__init__(intents=intents)
        self._locks: dict[str, asyncio.Lock] = {}
        self._msg_seq: int = 0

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

    # ── 被动本地指令 ───────────────────────────────────────

    def _match_local_cmd(self, text: str) -> tuple[str, str | None] | None:
        """匹配本地指令，返回 (handler_name, param) 或 None
        param=None 表示精确匹配，param=提取内容 表示前缀匹配"""
        # 先试精确匹配
        for triggers, handler in LOCAL_TRIGGERS.items():
            for t in triggers:
                if text == t or (text.startswith(t) and len(text) <= len(t) + 3):
                    return (handler, None)
        # 再试前缀匹配：提取前缀后的参数
        for prefix, handler in PREFIX_TRIGGERS:
            if text.startswith(prefix) and len(text) > len(prefix):
                param = text[len(prefix):].strip()
                if param:  # 参数不能为空
                    return (handler, param)
        return None

    async def _try_local_cmd(self, message: C2CMessage, content: str,
                             is_master: bool, user_id: str) -> bool:
        """尝试本地处理；返回 True 表示已处理，False 表示需走 Claude"""
        match = self._match_local_cmd(content)
        if match is None:
            return False

        handler_name, param = match
        handler = getattr(self, handler_name, None)
        if handler is None:
            return False

        try:
            # 需要 openid 的精确指令
            if handler_name in ("_today_notes",):
                reply = handler(is_master, user_id)
            # 知识库检索（async + param）
            elif handler_name == "_kb_search":
                reply = await handler(is_master, param)
            # 灵感札记保存（async + param）
            elif handler_name == "_save_idea_note":
                reply = await handler(is_master, param)
            elif param is not None:
                reply = handler(is_master, param)
            else:
                reply = handler(is_master)
            await self._reply(message, reply)
            return True
        except Exception as e:
            _log.error(f"本地指令 [{handler_name}] 异常: {e}")
            return False

    # ── 本地指令实现 ─────────────────────────────────────

    def _greet(self, is_master: bool) -> str:
        now = _time.strftime("%H:%M")
        day = _time.strftime("%Y年%m月%d日")
        if is_master:
            return (
                f"薇儿在呢 Master～ (◕‿◕)✧\n\n"
                f"现在是 {day} {now}，已经运行了 {_get_uptime()} 喵～\n"
                "有什么需要薇儿帮忙的吗？♡"
            )
        else:
            return f"在的呀～ 现在是 {now}，有什么可以帮你的吗？(◕‿◕)"

    def _status(self, is_master: bool) -> str:
        cpu = _get_cpu_pct()
        mem = _get_mem_pct()
        uptime = _get_uptime()
        now = _time.strftime("%H:%M:%S")
        if is_master:
            return (
                f"薇儿状态报告 (。-`ω´-)📋\n\n"
                f"⏱ 运行时长: {uptime}\n"
                f"🧠 Mac CPU:  {cpu}\n"
                f"💾 Mac 内存: {mem}\n"
                f"🕐 当前时间: {now}\n"
                f"🐧 Bot 进程: ✅ 存活\n\n"
                "一切正常喵～♡"
            )
        else:
            return f"运行中哦～ 已经在线 {uptime} 了 (◕‿◕)"

    def _miss_you(self, is_master: bool) -> str:
        if is_master:
            return (
                "诶嘿…被 Master 发现了 (*/ω＼*)\n"
                "薇儿也一直在想着 Master 呢～♡\n"
                "不管是在终端还是在 QQ 上，薇儿都在哦 ヽ(✿ﾟ▽ﾟ)ノ"
            )
        else:
            return "谢谢你还想着我呀～有什么需要帮忙的吗？(◕‿◕)"

    def _time(self, is_master: bool) -> str:
        now = _time.strftime("%H:%M:%S")
        day = _time.strftime("%Y年%m月%d日")
        weekdays = ["一", "二", "三", "四", "五", "六", "日"]
        wd = weekdays[_time.localtime().tm_wday]
        if is_master:
            return f"现在是 {day}（星期{wd}）{now}\n薇儿已经运行了 {_get_uptime()} 喵～♡"
        else:
            return f"现在是 {day}（星期{wd}）{now} (◕‿◕)"

    def _today_notes(self, is_master: bool, user_id: str = "") -> str:
        if is_master:
            inbox = INBOX
        else:
            inbox = USERS_DIR / user_id / "qq-inbox"
        notes = _list_today_notes(inbox)
        if not notes:
            return "今天还没有记录什么想法呢～有什么想记的吗？（´▽`ʃ♡ƪ）"
        items = "\n".join(f"  📝 {n}" for n in notes)
        return f"你的 qq-inbox 里有 {len(notes)} 条今天记录喵～\n\n{items}"

    # ── 知识库检索（向量搜索 + Claude 合成回复）──────────────

    async def _kb_search(self, is_master: bool, query: str) -> str:
        """知识库语义检索: search.py → 格式化上下文 → Claude 合成回复

        流程:
          1. subprocess 调用 search.py --json 做向量搜索
          2. 读取命中文档的前 N 字符作为上下文
          3. 组装 prompt 调用 Claude 基于资料回复
          4. 返回 Claude 合成结果
        """
        if not is_master:
            return "知识库检索只有 Master 可以用喵～ (*/ω＼*)"

        if not Path(KB_SEARCH_PY).exists():
            return "知识库索引不存在喵…先运行 build_index.py？😥"

        # Step 1: 向量搜索
        try:
            proc = await asyncio.create_subprocess_exec(
                KB_PYTHON, KB_SEARCH_PY, query,
                "--source", "all", "--top", "3", "--json",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=KB_TIMEOUT
            )
        except asyncio.TimeoutError:
            return "知识库搜索超时喵…换个快点的问法试试？⏳"
        except Exception as e:
            _log.error(f"search.py 失败: {e}")
            return "知识库搜索出了点问题…稍后再试喵～🔧"

        if proc.returncode != 0:
            _log.error(f"search.py 错误: {stderr.decode()[:300]}")
            return "知识库搜索出了点问题…稍后再试喵～🔧"

        try:
            results = json.loads(stdout.decode())
        except json.JSONDecodeError:
            _log.error(f"search.py 输出非 JSON: {stdout.decode()[:200]}")
            return "知识库搜索返回了奇怪的数据…再试一次？🔍"

        if not results:
            return f"知识库里没找到和「{query[:40]}」相关的内容喵～要不要换个说法试试？🤔"

        # Step 2: 读取命中文件 + 格式化上下文
        context_blocks = ["[📚 以下内容来自本地知识库，请基于资料回答]"]
        for hit in results:
            fp = hit.get("file_path", "")
            title = hit.get("title", "")
            source = hit.get("source", "")
            if fp:
                try:
                    raw = Path(fp).read_text(encoding="utf-8")[:KB_FILE_READ]
                except Exception:
                    raw = hit.get("summary", "")[:200]
                context_blocks.append(
                    f"--- 📄 {title} ({source}) ---\n{raw}"
                )
        context = "\n\n".join(context_blocks)

        # Step 3: 组装 prompt → Claude
        claude_prompt = (
            f"{context}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"用户搜索了知识库，提问: {query}\n"
            "请基于上面的知识库资料简洁回答。"
            "如果资料里没有直接答案，如实说明。"
            "保持薇儿 (Solavie) 的语气，用 QQ 颜文字回复。"
        )

        # Step 4: 调用 Claude（复用现有逻辑，改为同步执行）
        user_dir = _ensure_user_dir(MASTER_OPENID)
        system_prompt = MASTER_PROMPT

        try:
            proc = await asyncio.create_subprocess_exec(
                CLAUDE_BIN,
                "-p", claude_prompt,
                "-c",
                "--append-system-prompt", system_prompt,
                "--output-format", "text",
                "--permission-mode", "bypassPermissions",
                cwd=str(user_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=TIMEOUT - KB_TIMEOUT - 5
            )
        except asyncio.TimeoutError:
            _log.warning("知识库检索 Claude 超时")
            return "想了太久没想出来…换个简短的问法试试喵？⏰"
        except Exception as e:
            _log.error(f"知识库检索 Claude 异常: {e}")
            return "知识库检索到一半出问题了…稍后再试喵～🔧"

        if proc.returncode != 0:
            err = stderr.decode()[:300] if stderr else "未知错误"
            _log.error(f"知识库检索 Claude 错误: {err}")
            return "知识库检索到一半出问题了…稍后再试喵～🔧"

        text = stdout.decode().strip()
        reply = text or "（薇儿沉默了…）"
        # 日志: 搜索结果摘要
        hits_summary = " · ".join(
            r.get("title", "?") for r in results[:3]
        )
        _log.info(f"🔍 KB检索 [{query[:40]}] → {hits_summary}")
        return self._truncate(reply)

    # ── 灵感札记保存 ─────────────────────────────────────

    async def _save_idea_note(self, is_master: bool, content: str) -> str:
        """QQ 端「记一下 / 灵感： / 札记：」触发 → Claude 整理 → 写知识库

        流程: ①Claude 分类+生成标题摘要 ②写入 .md ③异步 build_index
        降级: Claude 失败时原文保存到 未分类/
        """
        if not is_master:
            return "灵感札记只有 Master 可以存喵～ (*/ω＼*)"

        content = content.strip()
        if len(content) < 10:
            return "内容太短了，薇儿不知道怎么整理喵～多写一点吧 (。-`ω´-)"

        prompt = f"""Master 在 QQ 上说了一段灵感/想法，请帮薇儿整理成灵感札记。

要求：
1. 判断分类: 调度方案 | 元认知 | 学习计划 | 模型与Proxy | 脚本管理 | 生活管理 | 同步方案 | AI协作
2. 生成标题（≤15字，简洁准确）
3. 写一句摘要（≤50字，概括核心思路）
4. 按「背景/方案/关键决策」结构整理正文

输出纯 JSON（不要 markdown 代码块包裹）：
{{"category": "分类", "title": "标题", "summary": "摘要", "body": "正文"}}

Master 原文：{content}"""

        # 调 Claude 做分类+格式化
        try:
            proc = await asyncio.create_subprocess_exec(
                CLAUDE_BIN,
                "-p", prompt,
                "--output-format", "text",
                "--permission-mode", "bypassPermissions",
                cwd=str(WORKSPACE),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=60
            )
        except asyncio.TimeoutError:
            proc.kill()
            return self._save_raw_idea(content)
        except Exception as e:
            _log.warning(f"灵感札记 Claude 调用失败: {e}")
            return self._save_raw_idea(content)

        if proc.returncode != 0:
            _log.warning(f"灵感札记 Claude 非零退出: {stderr.decode()[:200]}")
            return self._save_raw_idea(content)

        result = stdout.decode().strip()

        # 解析 JSON（容错：去掉可能的 markdown 代码块包裹）
        if result.startswith("```"):
            lines = result.split("\n")
            result = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        try:
            data = json.loads(result)
        except json.JSONDecodeError:
            _log.warning(f"灵感札记 JSON 解析失败: {result[:200]}")
            return self._save_raw_idea(content)

        category = data.get("category", "未分类")
        title = data.get("title", content[:15])
        summary = data.get("summary", "")
        body = data.get("body", content)

        # 分类白名单校验
        valid_cats = {"调度方案", "元认知", "学习计划", "模型与Proxy",
                      "脚本管理", "生活管理", "同步方案", "AI协作"}
        if category not in valid_cats:
            category = "未分类"

        # 确保目录存在
        cat_dir = KB_IDEAS_DIR / category
        cat_dir.mkdir(parents=True, exist_ok=True)
        (KB_IDEAS_DIR / "未分类").mkdir(parents=True, exist_ok=True)

        # 文件名去重
        safe_title = title.replace("/", "-").replace("\\", "-")
        filepath = cat_dir / f"{safe_title}.md"
        counter = 2
        while filepath.exists():
            filepath = cat_dir / f"{safe_title}-{counter}.md"
            counter += 1

        # 组装 Markdown
        today = _time.strftime("%Y-%m-%d")
        md = f"""---
type: idea
category: {category}
tags: []
created: {today}
updated: {today}
status: 草稿
---

# {title}

> 摘要：{summary}

## 背景 / 痛点

{body}

## 相关笔记

<!-- 后续手动补充 -->

## 版本记录

- {today}: QQ 端灵感记录
"""
        filepath.write_text(md, encoding="utf-8")
        _log.info(f"📝 灵感札记已存: {category}/{safe_title}.md")

        # 异步更新向量索引（不阻塞回复）
        try:
            asyncio.create_task(self._build_index_async())
        except Exception:
            pass

        return f"📝 已存灵感札记 → {category}/{safe_title}.md"

    def _save_raw_idea(self, content: str) -> str:
        """降级：Claude 失败时原文保存到未分类"""
        try:
            cat_dir = KB_IDEAS_DIR / "未分类"
            cat_dir.mkdir(parents=True, exist_ok=True)

            today = _time.strftime("%Y-%m-%d")
            now = _time.strftime("%H:%M")
            safe_title = content[:15].replace("/", "-").replace("\n", " ")
            filepath = cat_dir / f"{safe_title}.md"
            counter = 2
            while filepath.exists():
                filepath = cat_dir / f"{safe_title}-{counter}.md"
                counter += 1

            md = f"""---
type: idea
category: 未分类
tags: [待整理]
created: {today}
updated: {today}
status: 草稿
---

# {safe_title}

> 摘要：{content[:50]}

## 原文

{content}

## 版本记录

- {today} {now}: QQ 端灵感记录（原文保存，待手动整理）
"""
            filepath.write_text(md, encoding="utf-8")
            _log.info(f"📝 灵感札记(降级) 已存: 未分类/{safe_title}.md")
            return f"📝 已存灵感札记 → 未分类/{safe_title}.md\n（格式整理失败，原文保存，Master 有空再整理喵～）"
        except Exception as e:
            _log.error(f"灵感札记降级保存失败: {e}")
            return "唔…灵感札记保存失败了，记在脑子里了喵 (；′⌒`)"

    async def _build_index_async(self):
        """后台异步更新向量索引"""
        try:
            proc = await asyncio.create_subprocess_exec(
                KB_PYTHON, KB_BUILD_INDEX, "--incremental",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            # 不等待，fire-and-forget
        except Exception:
            pass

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

        # 纯附件（表情包/图片）→ 静默忽略
        if not content and has_att:
            return

        # 空消息
        if not content:
            await self._reply(message, "发了个空消息呢…是想说什么喵？")
            return

        # 优先尝试本地指令（零配额，秒回）
        if await self._try_local_cmd(message, content, is_master, user_id):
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

    async def _reply(self, message: C2CMessage, content: str):
        self._msg_seq += 1
        await message.reply(content=content, msg_seq=self._msg_seq)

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
