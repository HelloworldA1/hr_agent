"""
手动为某个候选人从当前状态跑完 LangGraph 全套流程。

用途：当 Agent 在中间某个节点因 LLM 超时/UI 异常打断时，让 HR 手动接续，跑完从
     resume_detected / resume_downloaded / parsed_and_scored 到终态的所有节点。

前提：
  1. BOSS 直聘客户端已经切到目标候选人的对话窗口
  2. Windows 平台

流程（严格对齐 Agent 主循环的行为）：
  A. 从 DB 读候选人当前 status
  B. 初始化 navigator + graph
  C. 用 skip_navigation=True 构建 state，跳过节点内部的"reset_to_unread + click_candidate"
     （因为 BOSS 已经在目标对话，不需要重新导航）
  D. graph.ainvoke() → LangGraph 会根据 status 自动路由到正确节点，一路跑到 END
  E. 打印最终状态

跑完的节点根据入参 status 决定：
  - resume_detected / resume_downloaded → check_resume → parse_and_score → 决策
    * A/B 且开自动约面 → send_schedule_options（发时间选项）
    * A/B 且未开自动约面 → wait_approval（转人工待审批）
    * C/D 且开自动拒 → click_not_suitable（点不合适 → rejected）
    * C/D 且未开自动拒 → wait_approval
  - parsed_and_scored → 走决策路由
  - resume_unrequest → send_request（发索要简历话术）
  - waiting_for_resume → check_resume（同上）
  - 其他状态 → 直接 END

用法（从 backend 目录）：
  python -m tools.manual_run_graph 戴朝霞
"""

import asyncio
import ctypes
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
    print(f"手动跑完 LangGraph 全流程")
    print(f"候选人: {boss_chat_name}")
    print("=" * 60)

    import aiomysql
    from src.db.database import get_pool, close_pool
    from src.perception.capture_windows import WindowsDesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.graph.runtime import init_runtime
    from src.graph.builder import build_graph

    exit_code = 0
    pool = await get_pool()

    try:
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

        print(f"[A] 候选人 id={candidate['id']}")
        print(f"    岗位: {candidate['position_name']}")
        print(f"    当前状态: {candidate['status']}")
        print()

        # ---------- B: 初始化 navigator + graph ----------
        print("[B] 初始化 navigator...")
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

        print(f"    BOSS 窗口: {window['width']}x{window['height']}")
        cap.activate_window()
        _time.sleep(1.0)

        print(f"    构建 LangGraph...")
        graph = build_graph()

        print()
        print(f"[C] 请确认 BOSS 当前对话是 '{boss_chat_name}'，5s 后开始")
        for i in range(5, 0, -1):
            print(f"    倒计时 {i}s ...", end="\r")
            _time.sleep(1)
        print(" " * 40)
        print()

        # ---------- D: 跑 LangGraph ----------
        initial_state = {
            "candidate_id": candidate["id"],
            "boss_chat_name": boss_chat_name,
            "position_name": candidate["position_name"] or "",
            "status": candidate["status"],
            # 关键：跳过节点内部的 reset_to_unread + click_candidate，因为 BOSS 已经在目标对话
            "skip_navigation": True,
        }
        print(f"[D] 调用 graph.ainvoke, initial state:")
        for k, v in initial_state.items():
            print(f"      {k}: {v}")
        print()

        try:
            result = await graph.ainvoke(initial_state)
            print()
            print(f"[E] Graph 执行完成，返回 state:")
            for k, v in result.items():
                # 简历数据太长，摘要显示
                display = str(v)
                if len(display) > 120:
                    display = display[:120] + "..."
                print(f"      {k}: {display}")
        except Exception as e:
            print()
            print(f"❌ Graph 执行异常: {type(e).__name__}: {e}")
            traceback.print_exc()
            exit_code = 1
            result = None

        # ---------- F: 打印数据库最终状态 ----------
        print()
        print(f"[F] 数据库最终状态:")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT status, match_score, recommendation, resume_path, match_report_path "
                    "FROM candidates WHERE id = %s",
                    (candidate["id"],),
                )
                final = await cur.fetchone()
                if final:
                    print(f"      status:            {final['status']}")
                    print(f"      match_score:       {final['match_score']}")
                    print(f"      recommendation:    {final['recommendation']}")
                    print(f"      resume_path:       {final['resume_path']}")
                    print(f"      match_report_path: {final['match_report_path']}")

        print()
        print("=" * 60)
        if exit_code == 0:
            print(f"✓ 全流程执行结束")
        else:
            print(f"✗ 流程中途异常，请查看堆栈")
        print("=" * 60)

    finally:
        # 显式关连接池，避免退出时的 aiomysql GC warning
        try:
            await close_pool()
        except Exception:
            pass

    return exit_code


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
