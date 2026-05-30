#!/usr/bin/env python3
"""
DeepSeek 终端对话工具

使用方法：
1. 设置环境变量 DEEPSEEK_API_KEY 或通过 --api-key 参数提供 API Key
2. 准备一个包含 .md 文件的目录（例如 ./prompts），脚本会读取所有 .md 文件内容作为系统提示词
3. 运行脚本：
   python deepseek_chat.py --dir /path/to/md/dir
4. 在终端中输入消息，按回车发送，输入 /exit 或 /quit 退出会话
"""

import os
import sys
import argparse
import glob
from pathlib import Path

# 尝试导入 OpenAI 库，若失败则提示安装
try:
    from openai import OpenAI
except ImportError:
    print("错误：未安装 openai 库，请运行：pip install openai")
    sys.exit(1)


def read_md_files(directory: str) -> str:
    """读取指定目录下所有 .md 文件的内容，合并为一个字符串"""
    md_files = glob.glob(os.path.join(directory, "*.md"))
    if not md_files:
        print(f"警告：在目录 {directory} 中未找到任何 .md 文件")
        return ""

    combined = []
    for file_path in sorted(md_files):  # 按文件名排序，保证顺序一致
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    combined.append(f"# 来自 {os.path.basename(file_path)}\n\n{content}")
        except Exception as e:
            print(f"读取文件 {file_path} 时出错：{e}")

    return "\n\n---\n\n".join(combined)


def main():
    parser = argparse.ArgumentParser(description="通过终端与 DeepSeek API 对话，使用 .md 文件作为系统提示词")
    parser.add_argument("--dir", required=True, help="包含 .md 文件的目录路径")
    parser.add_argument("--api-key", help="DeepSeek API Key（也可通过环境变量 DEEPSEEK_API_KEY 设置）")
    parser.add_argument("--model", default="deepseek-chat", help="使用的模型名称，默认为 deepseek-chat")
    parser.add_argument("--base-url", default="https://api.deepseek.com/v1", help="API 基础 URL")
    args = parser.parse_args()

    # 获取 API Key
    api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("错误：未提供 API Key。请通过 --api-key 参数或设置环境变量 DEEPSEEK_API_KEY")
        sys.exit(1)

    # 检查目录是否存在
    md_dir = args.dir
    if not os.path.isdir(md_dir):
        print(f"错误：目录不存在 - {md_dir}")
        sys.exit(1)

    # 读取所有 .md 文件内容作为系统提示词
    system_prompt = read_md_files(md_dir)
    if not system_prompt:
        print("错误：未找到任何有效的 .md 文件内容，无法继续")
        sys.exit(1)

    print(f"已加载 {md_dir} 下的 .md 文件作为系统提示词\n")
    print("=" * 60)
    print("DeepSeek 对话已启动。输入消息后按回车发送，输入 /exit 或 /quit 退出。")
    print("=" * 60)

    # 初始化 OpenAI 客户端（兼容 DeepSeek API）
    client = OpenAI(api_key=api_key, base_url=args.base_url)

    # 消息历史，以系统提示词开始
    messages = [
        {"role": "system", "content": system_prompt}
    ]

    # 交互循环
    while True:
        try:
            user_input = input("\n你: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n再见！")
            break

        if user_input.lower() in ("/exit", "/quit"):
            print("会话结束。")
            break

        if not user_input:
            continue

        # 添加用户消息到历史
        messages.append({"role": "user", "content": user_input})

        # 调用 API
        try:
            print("DeepSeek: ", end="", flush=True)
            response = client.chat.completions.create(
                model=args.model,
                messages=messages,
                stream=False,  # 如需流式输出可改为 True 并调整下方逻辑
            )
            assistant_reply = response.choices[0].message.content
            print(assistant_reply)

            # 将助手回复添加到历史
            messages.append({"role": "assistant", "content": assistant_reply})

        except Exception as e:
            print(f"\n请求出错：{e}")
            # 出错时移除刚才添加的用户消息，避免破坏对话连续性
            messages.pop()


if __name__ == "__main__":
    main()