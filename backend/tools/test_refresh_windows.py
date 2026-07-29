"""
测试脚本：在已打开的候选人对话中执行刷新操作
流程：激活窗口 → 在对话区域空白处右键 → 点击刷新菜单项

前提：BOSS 界面已打开某个候选人的对话

用法：
  python tools/test_refresh_windows.py
"""
import asyncio
import ctypes
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

import pyautogui

if sys.platform != "win32":
    print("仅支持 Windows")
    sys.exit(1)

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

pyautogui.FAILSAFE = False

from src.perception.capture_windows import WindowsDesktopCapture
from src.perception.analyzer import ScreenAnalyzer
from src.interaction.mouse import HumanMouse
from src.interaction.keyboard import HumanKeyboard
from src.interaction.navigator import BossNavigator
from src.llm.client import LLMClient
from src.utils.config_loader import load_config


async def main():
    config = load_config()

    print("初始化组件...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)

    # 1. 查找并激活 BOSS 窗口
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return
    print(f"找到窗口: {window['width']}x{window['height']} at ({window['x']},{window['y']})")

    cap.activate_window()
    time.sleep(1.5)

    # 2. 执行刷新操作
    print("\n开始执行刷新操作...")
    print("（右键点击对话区域空白处 → 点击刷新菜单项）")
    await navigator.refresh_page()

    print("\n刷新操作完成")


if __name__ == "__main__":
    asyncio.run(main())
