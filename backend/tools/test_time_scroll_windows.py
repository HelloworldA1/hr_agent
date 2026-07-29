"""
测试脚本：在已打开的约面试弹窗中测试时间列表滚动
前提：BOSS 已打开"线下面试邀请"弹窗，且已选好日期，时间选择器可见

用法：
  python tools/test_time_scroll_windows.py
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
from src.llm.client import LLMClient
from src.utils.config_loader import load_config


async def main():
    config = load_config()

    print("初始化组件...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)

    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return
    print(f"找到窗口: {window['width']}x{window['height']} at ({window['x']},{window['y']})")

    cap.activate_window()
    time.sleep(1.5)

    # 截图让 LLM 定位左列中心
    print("\n截图定位时间选择器左列...")
    coord_path = cap.screenshot_for_coord("detect")
    picker_info = await analyzer.locate_time_picker(coord_path, "左", "14:00")
    print(f"LLM 返回: {picker_info}")

    col_center = picker_info.get("column_center", {})
    if not col_center:
        print("未找到左列中心，测试结束")
        return

    ccx, ccy = cap.llm_to_screen(col_center["x"], col_center["y"])
    print(f"左列中心: LLM({col_center['x']},{col_center['y']}) → 屏幕({ccx},{ccy})")

    # 测试滚动
    print(f"\n移动鼠标到左列中心 ({ccx}, {ccy})...")
    pyautogui.moveTo(ccx, ccy)
    time.sleep(1)

    print("尝试向下滚动（moveTo + scroll, amount=-40）...")
    pyautogui.scroll(-40, x=ccx, y=ccy)
    time.sleep(2)

    print("再次向下滚动...")
    pyautogui.scroll(-40, x=ccx, y=ccy)
    time.sleep(2)

    print("再次向下滚动...")
    pyautogui.scroll(-40, x=ccx, y=ccy)
    time.sleep(2)

    print("\n滚动测试完成。观察时间列表是否有滚动？")
    print("如果没有滚动，接下来尝试键盘方向键...")
    time.sleep(2)

    # 备选方案：尝试键盘下键
    print("\n尝试键盘方向键（先点击列表项获取焦点）...")
    # 点击当前可见的第一个时间项（比如 08:00）
    target_info = picker_info.get("target_time", {})
    if target_info.get("found"):
        tx, ty = cap.llm_to_screen(target_info["x"], target_info["y"])
        print(f"点击时间项获取焦点: ({tx},{ty})")
        pyautogui.click(tx, ty)
    else:
        # 点击列中心
        print(f"点击列中心获取焦点: ({ccx},{ccy})")
        pyautogui.click(ccx, ccy)
    time.sleep(1)

    print("按下键 5 次...")
    for i in range(5):
        pyautogui.press("down")
        time.sleep(0.3)
    time.sleep(2)

    print("\n全部测试完成")


if __name__ == "__main__":
    asyncio.run(main())
