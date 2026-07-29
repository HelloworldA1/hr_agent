"""
测试脚本：刷新页面并验证 OCR 识别结果
使用方法：
1. 打开 BOSS 直聘，点进一个候选人的对话
2. 运行：python tools/test_refresh.py
3. 脚本会执行刷新操作，然后输出 OCR 识别到的全部文字
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")


async def main():
    from src.perception.capture import DesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.interaction.navigator import BossNavigator
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.llm.client import LLMClient
    from src.perception.ocr import ocr_screenshot

    print("=== 测试刷新页面 + OCR 验证 ===\n")

    cap = DesktopCapture()
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return

    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)

    print("[1] 激活 BOSS 窗口...")
    cap.activate_window()
    await asyncio.sleep(1.0)

    print("[2] 执行刷新操作...")
    await navigator.refresh_page()

    print("[3] 刷新完成，截图并 OCR 识别...\n")
    verify_path = cap.screenshot("detect")
    ocr_text = ocr_screenshot(verify_path)

    print("--- OCR 识别到的全部文字 ---")
    print(ocr_text)
    print("----------------------------\n")

    if "未选中联系人" in ocr_text:
        print("✓ 检测到「未选中联系人」，刷新成功")
    else:
        print("✗ 未检测到「未选中联系人」，刷新可能失败")


if __name__ == "__main__":
    asyncio.run(main())
