"""
单独测试 Step 8 下载流程（跳过 Step 7 的同意/导航部分）

前提：已打开余哲铭的对话窗口，对话中已有 PDF 简历卡片。

测试流程：
  1. 截图确认当前对话中有 PDF
  2. 定位并点击下载图标
  3. 等弹窗出现，定位并点击「存储」按钮
  4. 监听 ~/Downloads 出现新 PDF
  5. 移动到 data/resumes/{candidate_id}/

用法：
  cd backend
  conda activate agent_env
  python tools/test_download_resume.py
"""
import asyncio
import os
import sys

sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()

CANDIDATE_ID = "8edb1244-379e-4c6b-9749-4e08ef1c0a98"
BOSS_CHAT_NAME = "余哲铭"


async def main():
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.perception.analyzer import ScreenAnalyzer
    from src.perception.capture import DesktopCapture
    from src.utils.file_watcher import find_resume_pdf, move_pdf_to_dest

    # 初始化
    cap = DesktopCapture()
    window = cap.find_window()
    if not window:
        print("❌ 未找到 BOSS 窗口")
        return

    print(f"✓ BOSS 窗口: {window}")

    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    nav = BossNavigator(cap, analyzer, mouse, keyboard)

    # 激活窗口
    cap.activate_window()
    await asyncio.sleep(0.5)

    # --- Step 1: 截图确认 PDF 存在 ---
    print("\n[1/5] 截图检测当前对话状态...")
    screenshot_path = cap.screenshot("detect")
    status_result = await analyzer.check_resume_consent(screenshot_path)
    print(f"      结果: {status_result}")

    if not status_result.get("has_pdf"):
        print("❌ 当前对话中未检测到 PDF，无法测试下载流程")
        return

    print("      ✓ 确认有 PDF")

    # --- Step 2: 定位并点击下载图标 ---
    print("\n[2/5] 定位 PDF 下载图标...")
    coord_path = cap.screenshot_for_coord("detect")
    icon_result = await analyzer.locate_pdf_download_icon(coord_path)
    print(f"      LLM 返回坐标: {icon_result}")

    x, y = icon_result.get("x"), icon_result.get("y")
    if x is None or y is None:
        print("❌ 下载图标定位失败")
        return

    screen_x, screen_y = cap.llm_to_screen(x, y)
    print(f"      屏幕坐标: ({screen_x}, {screen_y})")
    print("      点击下载图标...")
    mouse.click_at(screen_x, screen_y)

    # --- Step 3: 等弹窗 → AppleScript 点击存储 ---
    print("\n[3/5] 等待下载弹窗（1.5s）...")
    await asyncio.sleep(1.5)

    print("      通过 AppleScript 点击「存储」按钮...")
    save_ok = await nav.confirm_save_dialog()
    print(f"      ✓ 确认结果: {save_ok}")

    # --- Step 4: 在 ~/Downloads 中按名字查找 PDF ---
    downloads_dir = os.path.expanduser("~/Downloads")
    print(f"\n[4/5] 在 {downloads_dir} 中查找包含「{BOSS_CHAT_NAME}」的 PDF...")
    pdf_path = await find_resume_pdf(downloads_dir, BOSS_CHAT_NAME, timeout=10)

    if not pdf_path:
        print(f"❌ 未找到包含「{BOSS_CHAT_NAME}」的 PDF")
        return

    print(f"      ✓ 检测到新文件: {pdf_path}")

    # --- Step 5: 移动到 data/resumes/ ---
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dest_dir = os.path.join(base_dir, "data", "resumes", CANDIDATE_ID)
    print(f"\n[5/5] 移动到 {dest_dir} ...")
    final_path = move_pdf_to_dest(pdf_path, dest_dir)
    print(f"      ✓ 最终路径: {final_path}")

    print(f"\n{'='*50}")
    print(f"✓ 下载测试完成！")
    print(f"  文件: {os.path.basename(final_path)}")
    print(f"  路径: {final_path}")


if __name__ == "__main__":
    asyncio.run(main())
