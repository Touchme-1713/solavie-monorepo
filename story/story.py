#!/usr/bin/env python3                                                                                                                                                             
"""                                                                                                                                                                                
story.py — 薇儿·叙事创作助手                                                                                                                                                       
                                                                                                                                                                                    
终端交互式小说创作助手，加载 .md 文件作为系统提示词，                                                                                                                              
支持彩色输出、流式响应、对话保存/加载。                                                                                                                                            
                                                                                                                                                                                    
使用方法：                                                                                                                                                                         
    export DEEPSEEK_API_KEY=your_key
    python story.py

    或
    python story.py --api-key your_key

命令：
    /exit  退出
    /save  保存当前对话
    /load  加载历史对话
    /new   清空历史重新开始
    /help  显示帮助
"""
import os                                                                                                                                                    
try:
    import readline  # macOS 下可能不可靠，容错处理
except ImportError:
    pass
import sys
import json
import glob
import argparse
from datetime import datetime
from pathlib import Path

try:
    from openai import OpenAI
except ImportError:
    print("\033[31m错误：未安装 openai 库，请运行：pip install openai\033[0m")
    sys.exit(1)
# === ANSI 颜色 ===                                                                                                                                      
C = {
    "cyan": "\033[36m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "red": "\033[31m",
    "blue": "\033[34m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "reset": "\033[0m",
}


def banner():
    """显示启动画面"""
    print()
    print(f"  {C['cyan']}{C['bold']}🎀 薇儿·叙事创作助手 v2.0{C['reset']}")
    print(f"  {C['dim']}{'━' * 40}{C['reset']}")
    print()


def read_md_files(directory: str) -> str:
    """读取指定目录下所有 .md 文件的内容，合并为一个字符串"""
    md_files = glob.glob(os.path.join(directory, "*.md"))
    if not md_files:
        print(f" {C['yellow']}⚠ 警告：在目录 {directory} 中未找到任何 .md 文件{C['reset']}")
        return ""

    combined = []
    for file_path in sorted(md_files):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    combined.append(f"# 来自 {os.path.basename(file_path)}\n\n{content}")
        except Exception as e:
            print(f" {C['red']}✖ 读取文件 {file_path} 时出错：{e}{C['reset']}")

    return "\n\n---\n\n".join(combined)

def save_conversation(messages):                                                                                                                                                   
    """保存对话历史到文件"""                                                                                                                                                       
    save_dir = Path(__file__).parent / "story_conversations"                                                                                                                       
    save_dir.mkdir(exist_ok=True)                                                                                                                                                  
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")                                                                                                                           
    filepath = save_dir / f"conversation_{timestamp}.json"                                                                                                                         
    # 过滤掉 system 消息，只保存用户和助手的对话                                                                                                                                   
    save_data = [m for m in messages if m["role"] in ("user", "assistant")]                                                                                                        
    with open(filepath, "w", encoding="utf-8") as f:                                                                                                                               
        json.dump(save_data, f, ensure_ascii=False, indent=2)                                                                                                                      
    print(f" {C['green']}✓ 对话已保存：{filepath}{C['reset']}")                                                                                                                    
    return filepath                                                                                                                                                                
                                                                                                                                                                                    
                                                                                                                                                                                    
def load_conversation(filepath):
    """加载对话历史"""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f" {C['red']}✖ 加载失败：{e}{C['reset']}")
        return None

def list_saved_conversations():
    """列出已保存的对话"""
    save_dir = Path(__file__).parent / "story_conversations"
    if not save_dir.exists():
        print(f" {C['yellow']}⚠ 还没有保存过对话{C['reset']}")
        return []
    files = sorted(save_dir.glob("conversation_*.json"))
    if not files:
        print(f" {C['yellow']}⚠ 还没有保存过对话{C['reset']}")
        return []
    print(f"\n {C['cyan']}📂 已保存的对话：{C['reset']}")
    for i, f in enumerate(files, 1):
        size = os.path.getsize(f)
        print(f"   {i}. {f.name} ({size} bytes)")
    return files

def print_help():
    """显示帮助信息"""
    help_text = f"""
{C['cyan']}{C['bold']}📖 可用命令{C['reset']}
{C['dim']}{'━' * 40}{C['reset']}
{C['green']}/exit{C['reset']}  或 {C['green']}/quit{C['reset']}  退出程序
{C['green']}/save{C['reset']}              保存当前对话到文件
{C['green']}/load{C['reset']}              加载历史对话
{C['green']}/new{C['reset']}               清空对话历史（保留系统提示词）
{C['green']}/help{C['reset']}              显示此帮助信息

{C['dim']}提示：直接输入文字即可与 AI 对话喵~{C['reset']}
"""
    print(help_text)
    
def main():                                                                                                                                                     
    parser = argparse.ArgumentParser(description="薇儿·叙事创作助手")
    parser.add_argument("--api-key", help="DeepSeek API Key（也可通过环境变量 DEEPSEEK_API_KEY 设置）")
    parser.add_argument("--model", default="deepseek-chat", help="使用的模型名称，默认为 deepseek-chat")
    parser.add_argument("--base-url", default="https://api.deepseek.com/v1", help="API 基础 URL")
    parser.add_argument("--dir", default=None, help="包含 .md 文件的目录（默认使用脚本所在目录）")
    args = parser.parse_args()

    # API Key
    api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print(f" {C['red']}✖ 未提供 API Key。请通过 --api-key 参数或设置环境变量 DEEPSEEK_API_KEY{C['reset']}")
        sys.exit(1)

    # .md 目录
    md_dir = args.dir or os.path.dirname(os.path.abspath(__file__))
    if not os.path.isdir(md_dir):
        print(f" {C['red']}✖ 目录不存在 - {md_dir}{C['reset']}")
        sys.exit(1)

    # 读取系统提示词
    system_prompt = read_md_files(md_dir)
    if not system_prompt:
        print(f" {C['red']}✖ 未找到任何有效的 .md 文件内容{C['reset']}")
        sys.exit(1)

    # 启动画面
    banner()
    loaded_files = glob.glob(os.path.join(md_dir, "*.md"))
    for f in sorted(loaded_files):
        print(f" {C['dim']}📄 {os.path.basename(f)}{C['reset']}")
    print(f" {C['green']}✓ 已加载 {len(loaded_files)} 个文件作为系统预设{C['reset']}")
    print(f" {C['dim']}💡 输入 /help 查看命令列表{C['reset']}")

    # 初始化客户端
    client = OpenAI(api_key=api_key, base_url=args.base_url)
    MAX_HISTORY_ROUNDS = 20  # 最多保留 20 轮对话历史

    # 消息历史
    messages = [{"role": "system", "content": system_prompt}]

    # 交互循环
    while True:
        try:
            user_input = input(f"\n {C['bold']}{C['blue']}你:{C['reset']} ").strip()
        except (KeyboardInterrupt, EOFError):
            print(f"\n {C['yellow']}👋 再见喵~{C['reset']}")
            break

        # === 命令处理 ===
        if user_input.lower() in ("/exit", "/quit"):
            print(f" {C['yellow']}👋 再见喵~{C['reset']}")
            break

        if user_input == "/help":
            print_help()
            continue

        if user_input == "/save":
            save_conversation(messages)
            continue

        if user_input == "/load":                                                                                                                                                          
           files = list_saved_conversations()                                                                                                                                             
           if files:                                                                                                                                                                      
                try:                                                                                                                                                                       
                    idx = input(f" {C['cyan']}请输入编号: {C['reset']}").strip()                                                                                                           
                    if not idx:                                                                                                                                                            
                        continue                                                                                                                                                           
                    filepath = files[int(idx) - 1]
                    loaded = load_conversation(filepath)
                    if loaded:
                        system_msg = messages[0]
                        messages = [system_msg] + loaded
                        print(f" {C['green']}✓ 已加载 {len(loaded)} 条对话记录{C['reset']}")
                except (ValueError, IndexError):
                    print(f" {C['red']}✖ 无效编号{C['reset']}")
                except (KeyboardInterrupt, EOFError):  # ← 新增！
                    print(f"\n {C['yellow']}⚠ 已取消加载{C['reset']}")
           continue
        
        if user_input == "/new":
            system_msg = messages[0]
            messages = [system_msg]
            print(f" {C['green']}✓ 对话历史已清空{C['reset']}")
            continue

        if not user_input:
            continue

        # === 正常对话 ===
        messages.append({"role": "user", "content": user_input})
        # 裁剪历史：保留 system + 最近 MAX_HISTORY_ROUNDS 轮
        if len(messages) > MAX_HISTORY_ROUNDS * 2 + 1:
              system_msg = messages[0]
              recent = messages[-(MAX_HISTORY_ROUNDS * 2):]
              messages = [system_msg] + recent
              print(f"\n {C['dim']}💬 已裁剪对话历史（保留最近 {MAX_HISTORY_ROUNDS} 轮）{C['reset']}")

        try:
            print(f" {C['cyan']}🤖 助手:{C['reset']} ", end="", flush=True)
            response = client.chat.completions.create(
                model=args.model,
                messages=messages,
                stream=True,
            )   

            full_reply = ""
            for chunk in response:
                try:
                    chunk_content = chunk.choices[0].delta.content or ""
                except (AttributeError, IndexError):
                    continue  # ← 跳过异常/非标准 chunk，不崩
                if chunk_content:
                    print(chunk_content, end="", flush=True)
                    full_reply += chunk_content

            print()
            messages.append({"role": "assistant", "content": full_reply})

        except Exception as e:
            print(f"\n {C['red']}✖ 请求出错：{e}{C['reset']}")

if __name__ == "__main__":
    main()