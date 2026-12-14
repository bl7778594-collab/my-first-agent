import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from google.genai.types import GenerateContentConfig


def save_markdown(filename: str, content: str) -> str:
    """将 Markdown 内容保存到当前工作目录，覆盖同名文件。

    Args:
        filename: 要保存的文件名，例如 notes.md，不包含目录路径。
        content: 要写入文件的完整 Markdown 内容。
    """
    # 只接受当前目录中的文件名
    if not filename or Path(filename).name != filename:
        return "保存失败：请提供当前目录下的文件名，不要包含目录路径。"

    try:
        Path(filename).write_text(content, encoding="utf-8")
    except OSError as error:
        return f"保存失败：{error}"
    return f"保存成功：已将内容写入 {filename}。"


def main():
    # 从脚本同级的 .env 读取 API 密钥
    load_dotenv(Path(__file__).resolve().with_name(".env"))
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("请在同级目录的 .env 文件中配置 GEMINI_API_KEY。")

    with genai.Client(api_key=api_key) as client:
        # 注册本地函数，SDK 默认自动执行工具调用并回传结果
        chat = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=GenerateContentConfig(tools=[save_markdown]),
        )
        print("Gemini Agent 已启动，输入 exit 退出。")

        while True:
            try:
                user_input = input("你：").strip()
            except (KeyboardInterrupt, EOFError):
                print("\n对话已结束。")
                break

            if user_input.lower() == "exit":
                print("对话已结束。")
                break
            if not user_input:
                continue

            try:
                # 复用同一个会话，保留多轮对话上下文
                response = chat.send_message(user_input)
                print(f"AI：{response.text or '未收到文本回复。'}\n")
            except errors.APIError as error:
                print(f"请求失败：{error}\n")


if __name__ == "__main__":
    main()
