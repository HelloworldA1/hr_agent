"""
测试脚本：点击"不合适"按钮
使用方法：
1. 打开 BOSS 直聘，进入某个候选人的对话界面
2. 运行此脚本：python tools/test_not_suitable.py
3. 脚本会在 5 秒后执行点击（给你时间切换到 BOSS 窗口）
4. 观察是否成功触发"不合适"标记
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from src.interaction.mouse import HumanMouse
from src.interaction.keyboard import HumanKeyboard
from src.perception.capture import DesktopCapture
from src.perception.analyzer import ScreenAnalyzer
from src.llm.client import LLMClient
from src.interaction.navigator import BossNavigator


async def main():
    print("=== 测试「不合适」按钮点击 ===")
    print("请确保 BOSS 直聘已打开某个候选人的对话界面")
    print("5 秒后开始执行...\n")
    time.sleep(5)

    cap = DesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)

    print("[1/3] 激活 BOSS 窗口...")
    cap.activate_window()
    await asyncio.sleep(1.0)

    print("[2/3] 点击「不合适」按钮（连点两次）...")
    result = await navigator.click_not_suitable_button()
    print(f"[3/3] 完成，返回值: {result}")
    print("\n请观察 BOSS 直聘界面是否成功标记为不合适。")


if __name__ == "__main__":
    asyncio.run(main())
