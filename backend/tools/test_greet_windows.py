"""
测试脚本：在推荐页面找到「打招呼」按钮并点击
流程：截图 → LLM定位打招呼按钮 → 点击 → 检测VIP弹窗 → 有则关闭，无则停止

用法：
  python tools/test_greet_windows.py
"""
import asyncio
import ctypes
import os
import sys
import time
from pathlib import Path

# 添加项目根目录到 path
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
from src.llm.client import LLMClient
from src.utils.config_loader import load_config


async def main():
    config = load_config()

    print("初始化组件...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()

    # 1. 查找并激活 BOSS 窗口
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return
    print(f"找到窗口: {window['width']}x{window['height']} at ({window['x']},{window['y']})")

    cap.activate_window()
    time.sleep(1.5)

    # 2. 截图（用于 LLM 定位）
    print("\n截图中...")
    coord_path = cap.screenshot_for_coord("detect")
    print(f"截图已保存: {coord_path}")

    # 3. LLM 定位「打招呼」按钮
    print("\nLLM 定位「打招呼」按钮...")
    loop = asyncio.get_event_loop()
    greet_info = await analyzer.locate_recommend_greet_button(coord_path)
    print(f"LLM 返回: {greet_info}")

    if not greet_info.get("found"):
        print("\n未找到打招呼按钮，测试结束")
        return

    llm_x, llm_y = greet_info["x"], greet_info["y"]
    screen_x, screen_y = cap.llm_to_screen(llm_x, llm_y)
    print(f"LLM 坐标: ({llm_x}, {llm_y}) → 屏幕坐标: ({screen_x}, {screen_y})")

    # 4. 先移动鼠标到目标位置（不点击），让你确认位置
    print(f"\n移动鼠标到目标位置（确认是否准确）...")
    pyautogui.moveTo(screen_x, screen_y, duration=0.5)
    time.sleep(2)

    # 5. 点击
    print("点击打招呼按钮...")
    mouse.click_at(screen_x, screen_y)
    time.sleep(2)

    # 6. 截图检测是否弹出 VIP 付费弹窗
    print("\n检测 VIP 弹窗...")
    check_path = cap.screenshot_for_coord("detect")
    popup_info = await analyzer.check_payment_popup(check_path)
    print(f"VIP 弹窗检测: {popup_info}")

    if popup_info.get("found"):
        print("\n检测到 VIP 弹窗，点击关闭...")
        close_pos = config.screen.close_popup
        if close_pos:
            cx, cy = cap.img_to_screen(close_pos.img_x, close_pos.img_y)
            print(f"关闭按钮: img({close_pos.img_x},{close_pos.img_y}) → screen({cx},{cy})")
            mouse.click_at(cx, cy)
            print("已点击关闭")
        else:
            print("未配置 close_popup 坐标，无法关闭")
    else:
        print("\n无 VIP 弹窗，打招呼成功！")

    print("\n测试完成")


if __name__ == "__main__":
    asyncio.run(main())
