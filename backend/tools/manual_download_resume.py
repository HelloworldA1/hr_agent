"""
手动重试单个候选人的简历下载 + 后续流程。

前提：
  1. BOSS 直聘客户端已经打开，并且**已切到目标候选人的对话窗口**
  2. 对话中已有 PDF 简历卡片（或有"同意"按钮，脚本会先点同意）
  3. Windows 平台

流程（对齐 nodes.py::check_resume 的逻辑）：
  A. 从 DB 查候选人（用 boss_chat_name）
  B. 截图检测对话状态：
       - 有 PDF → 直接进 D
       - 有同意按钮 → 点同意 → 等 5s → 再检测 → 有 PDF 进 D，无 PDF 提示"重载对话"退出
       - 都没 → 报错退出
  C. （略）
  D. 点 PDF 下载图标
  E. 处理保存弹窗（Windows: 按 Alt+S 或用 confirm_save_dialog）
  F. 监听 ~/Downloads 出现新 PDF
  G. 移动到 data/resumes/{candidate_id}/
  H. 更新 DB：resume_path + status='resume_downloaded'

用法（从 backend 目录）：
  python -m tools.manual_download_resume 戴朝霞

注意：这个脚本**不做候选人导航**（不点击左侧列表、不搜索）。BOSS 窗口必须已经在目标
     候选人的对话里，否则会给别人下载简历/更新错人的 DB。
"""

import asyncio
import ctypes
import os
import sys
import time as _time
import traceback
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


async def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1

    boss_chat_name = sys.argv[1]

    print("=" * 60)
    print(f"手动重试简历下载")
    print(f"候选人: {boss_chat_name}")
    print("=" * 60)

    import aiomysql
    from src.db.database import get_pool
    from src.perception.capture_windows import WindowsDesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.graph.runtime import init_runtime
    from src.utils.file_watcher import find_resume_pdf, move_pdf_to_dest

    pool = await get_pool()

    # ---------- A: 查候选人 ----------
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, boss_chat_name, position_name, status "
                "FROM candidates WHERE boss_chat_name = %s",
                (boss_chat_name,),
            )
            candidate = await cur.fetchone()

    if not candidate:
        print(f"❌ 未在数据库找到候选人 '{boss_chat_name}'")
        return 1

    candidate_id = candidate["id"]
    print(f"[A] 候选人: {boss_chat_name} (id={candidate_id})")
    print(f"    岗位: {candidate['position_name']}")
    print(f"    状态: {candidate['status']}")
    print()

    # ---------- 初始化 navigator ----------
    print("[--] 初始化 navigator...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    nav = BossNavigator(cap, analyzer, mouse, keyboard)
    init_runtime(nav)

    window = cap.find_window()
    if not window:
        print(f"❌ 未找到 BOSS 直聘窗口")
        return 1

    print(f"[--] 激活 BOSS 窗口 ({window['width']}x{window['height']})")
    cap.activate_window()
    _time.sleep(1.5)

    print(f"[--] 请确保 BOSS 当前对话是 '{boss_chat_name}'，5 秒后开始流程")
    for i in range(5, 0, -1):
        print(f"     倒计时 {i}s ...", end="\r")
        _time.sleep(1)
    print(" " * 40)
    print()

    # ---------- B: 检测对话状态 ----------
    print("[B] 截图检测对话状态...")
    screenshot_path = cap.screenshot("detect")
    status = await analyzer.check_resume_consent(screenshot_path)
    print(f"    LLM 返回: {status}")

    has_pdf = bool(status.get("has_pdf"))
    consent_button = bool(status.get("consent_button"))

    if not has_pdf and not consent_button:
        print(f"❌ 对话中既没有 PDF 也没有同意按钮，请检查是否是正确的候选人对话")
        return 1

    # ---------- 情况：有同意按钮但无 PDF → 点同意 → 等待 → 复检 ----------
    if consent_button and not has_pdf:
        print("[B'] 检测到同意卡片，点击同意...")
        clicked = await nav.click_consent_button()
        if not clicked:
            print("❌ 同意按钮定位失败，请重试")
            return 1
        print("     ✓ 已点同意，等待 5s 让简历卡片出现...")
        await asyncio.sleep(5.0)

        print("[B''] 复检对话状态...")
        screenshot_path = cap.screenshot("detect")
        status = await analyzer.check_resume_consent(screenshot_path)
        print(f"     LLM 返回: {status}")
        has_pdf = bool(status.get("has_pdf"))
        if not has_pdf:
            print("❌ 点了同意但 PDF 仍未出现，可能需要在 Agent 里跑「重载对话」")
            print("   建议：把状态改回 waiting_for_resume 让下一轮 Agent 自动处理")
            return 1

    # ---------- D: 点 PDF 下载图标 ----------
    print()
    print("[D] 定位并点击 PDF 下载图标...")
    dl_clicked = await nav.click_pdf_download_icon()
    if not dl_clicked:
        print(f"❌ 下载图标定位失败")
        return 1
    print("    ✓ 已点击下载图标")

    # ---------- E: 处理保存弹窗 ----------
    print()
    print("[E] 处理保存对话框...")
    save_ok = await nav.confirm_save_dialog()
    print(f"    结果: {save_ok}")

    # ---------- F: 监听 ~/Downloads ----------
    downloads_dir = os.path.expanduser("~/Downloads")
    print()
    print(f"[F] 在 {downloads_dir} 中查找包含 '{boss_chat_name}' 的 PDF...")
    pdf_path = await find_resume_pdf(downloads_dir, boss_chat_name, timeout=15)

    if not pdf_path:
        print(f"❌ 15s 内未找到包含 '{boss_chat_name}' 的 PDF")
        print(f"   可能原因：保存对话框没弹出/没确认成功，或者 BOSS 下载失败")
        return 1

    print(f"    ✓ 找到: {pdf_path}")

    # ---------- G: 移动到 data/resumes/ ----------
    print()
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dest_dir = os.path.join(base_dir, "data", "resumes", str(candidate_id))
    print(f"[G] 移动到 {dest_dir}")
    final_path = move_pdf_to_dest(pdf_path, dest_dir)
    print(f"    ✓ 最终路径: {final_path}")

    # ---------- H: 更新 DB ----------
    print()
    print("[H] 更新数据库...")
    try:
        # 存相对路径（跟 Agent 主流程一致）
        rel_path = os.path.relpath(final_path, base_dir).replace("\\", "/")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET resume_path = %s, status = 'resume_downloaded', "
                    "updated_at = NOW() WHERE id = %s",
                    (rel_path, candidate_id),
                )
                await conn.commit()
        print(f"    ✓ resume_path = {rel_path}")
        print(f"    ✓ status = resume_downloaded")
    except Exception as e:
        print(f"❌ DB 更新失败: {e}")
        traceback.print_exc()
        print(f"\n⚠️ 文件已保存但 DB 未更新。请手动执行：")
        print(f"  UPDATE candidates SET resume_path = '{rel_path}', status = 'resume_downloaded' WHERE id = '{candidate_id}';")
        return 1

    print()
    print("=" * 60)
    print(f"✓ 简历下载补救完成")
    print(f"下一轮 Agent 扫描时会从 resume_downloaded 状态继续（解析 + 评分）")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
