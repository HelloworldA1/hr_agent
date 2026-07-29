"""
测试脚本：OCR 定位并点击指定候选人
使用方法：
1. 打开 BOSS 直聘，停在未读列表页面
2. 运行：python tools/test_click_candidate.py 刘扬
3. 脚本会自动切到 BOSS 窗口，在未读列表中找到该候选人并点击
4. 输出验证结果（右侧打开的对话对象姓名）
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")


async def main():
    if len(sys.argv) < 2:
        print("用法: python tools/test_click_candidate.py <姓名>")
        print("示例: python tools/test_click_candidate.py 刘扬")
        return

    target_name = sys.argv[1]

    from src.perception.capture import DesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.interaction.navigator import BossNavigator
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.llm.client import LLMClient

    print(f"=== 测试点击候选人: {target_name} ===\n")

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

    print(f"[1] 激活 BOSS 窗口...")
    cap.activate_window()
    await asyncio.sleep(1.0)

    print(f"[2] 在未读列表中查找并点击「{target_name}」...")
    result, misclicked = await navigator.click_candidate(target_name)

    print(f"\n=== 结果 ===")
    print(f"  点击结果: {result}")
    if misclicked:
        print(f"  误点人名: {misclicked}")

    if result == "ok":
        print(f"\n[3] 再次验证当前对话对象...")
        verify_path = cap.screenshot("detect")
        actual_name = await navigator._verify_chat_target_ocr(verify_path)
        print(f"  验证姓名: {actual_name}")
        if target_name in actual_name or actual_name in target_name:
            print(f"  ✓ 匹配成功")
        else:
            print(f"  ✗ 不匹配（目标={target_name}，实际={actual_name}）")
    elif result == "defer":
        print(f"  未找到「{target_name}」")


if __name__ == "__main__":
    asyncio.run(main())
