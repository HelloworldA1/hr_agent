"""
测试脚本：完整扫描流程（OCR 识别 + 滚动翻页 + 去重 + 到底检测）
使用方法：
1. 确保 BOSS 直聘已打开
2. 运行：python tools/test_full_scan.py
3. 脚本会自动切到 BOSS 窗口，执行完整的未读列表扫描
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
    from src.perception.scanner import UnreadScanner
    from src.interaction.navigator import BossNavigator
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.llm.client import LLMClient

    print("=== 完整扫描流程测试 ===\n")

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
    scanner = UnreadScanner(cap, analyzer, navigator)

    print("开始扫描...\n")
    result = await scanner.scan_all()

    print(f"\n=== 扫描结果 ===")
    print(f"总页数: {result.total_pages}")
    print(f"候选人数: {result.total_candidates}")
    print(f"\n--- 每页识别详情 ---")
    for page in result.pages:
        page_num = page["page"]
        is_end = page["llm_response"].get("is_end", False)
        all_candidates = page["llm_response"].get("unread_candidates", [])
        new_candidates = page["new_candidates"]
        print(f"\n  第 {page_num} 页 (到底={is_end}):")
        print(f"    OCR 识别: {all_candidates}")
        print(f"    新增: {new_candidates}")

    print(f"\n--- 最终候选人列表 ---")
    for i, name in enumerate(result.merged_candidates, 1):
        print(f"  {i}. {name}")

    if not result.merged_candidates:
        print("  （无未读候选人）")


if __name__ == "__main__":
    asyncio.run(main())
