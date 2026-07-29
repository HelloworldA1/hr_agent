"""
测试脚本：约面试卡片发送流程（DRY-RUN 模式）
前提：BOSS 已打开某个候选人的对话窗口

流程：
  1. 跳过 Step 1.5（check_reinvite_card=False，不做重新邀约检查）
  2. 走到 Step 8（选完起止时间）后立即返回
  3. 不点发送按钮、不做 Step 11 验证 —— 不会真的发出面试卡片

用于验证：
  - Step 4 日期定位（含"目标月份未到达"和"目标日未找到"两处 raise）
  - Step 7/8 时间定位（找不到时间时的 raise）
  - Step 5/9 用缓存坐标是否漂移

用法：
  python tools/test_send_interview_card_windows.py [日期] [开始时间] [结束时间]

示例：
  python tools/test_send_interview_card_windows.py 2026-07-05 14:00 15:00

不传参数则使用默认值（明天 14:00-15:00）
"""
import asyncio
import ctypes
import sys
import time
from datetime import datetime, timedelta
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
    # 解析参数
    if len(sys.argv) >= 4:
        date = sys.argv[1]
        start_time = sys.argv[2]
        end_time = sys.argv[3]
    else:
        # 默认：明天 14:00-15:00
        tomorrow = datetime.now().date() + timedelta(days=1)
        date = tomorrow.isoformat()
        start_time = "14:00"
        end_time = "15:00"

    print(f"=== 约面试卡片 DRY-RUN 测试 ===")
    print(f"日期: {date}")
    print(f"时间: {start_time} - {end_time}")
    print(f"模式: dry_run=True, check_reinvite_card=False")
    print(f"注意: 不会真的发出面试卡片")
    print()

    config = load_config()

    print("初始化组件...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)

    # 查找窗口
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return
    print(f"找到窗口: {window['width']}x{window['height']} at ({window['x']},{window['y']})")

    # 激活窗口
    cap.activate_window()
    time.sleep(1.5)

    # 执行发送面试卡片（DRY-RUN）
    print(f"\n开始 DRY-RUN 流程...")
    print(f"  Step 1:    点击约面试按钮")
    print(f"  Step 1.5:  跳过（check_reinvite_card=False）")
    print(f"  Step 2:    LLM 定位弹窗元素（date_input / time_input / send_button）")
    print(f"  Step 3-4:  选择日期 {date}")
    print(f"  Step 5:    点击时间输入框（复用 Step 2 缓存坐标）")
    print(f"  Step 6-8:  选择时间 {start_time}-{end_time}")
    print(f"  Step 9:    ⏹ dry_run 早退，不点发送")
    print()

    try:
        await navigator.send_interview_card(
            date, start_time, end_time,
            check_reinvite_card=False,
            dry_run=True,
        )
        print("\n✓ DRY-RUN 流程走完，未真实发送")
        print("  请人工确认：面试弹窗中日期/时间是否已正确选中")
    except Exception as e:
        print(f"\n✗ 流程中断: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
