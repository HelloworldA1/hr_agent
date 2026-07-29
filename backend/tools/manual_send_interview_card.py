"""
手动为某个候选人补发面试卡片 + 更新 DB。

用途：当 Agent 在 scheduling_interview 阶段被 LLM 超时打断（未读已被消化但没处理），
     候选人卡在中间状态。此脚本让 HR 手动完成"发送面试卡片 + 数据库落地"这套流程。

前提：
  1. BOSS 直聘客户端已经切到这个候选人的对话窗口（脚本不做导航/点击候选人）
  2. .env 已配置好 LLM_API_KEY / LLM_BASE_URL / DB_PASSWORD
  3. 数据库可访问

用法（从 backend 目录）：
  python -m tools.manual_send_interview_card <候选人姓名> <YYYY-MM-DD> <HH:MM> <HH:MM>

示例：
  python -m tools.manual_send_interview_card 董政翰 2026-07-19 16:30 17:30

脚本流程（严格对齐 Agent 正常流）：
  1. 查候选人（DB）
  2. 查岗位 & 面试官（DB）
  3. 双重占用检查（DB, 每个 1h 时段最多 2 人）
  4. 初始化 navigator（打开 BOSS 窗口）
  5. 调 nav.send_interview_card(...)（真实发送，非 dry_run）
  6. 成功 → INSERT interview_slots + UPDATE candidates.status='interview_card_sent'
  7. 失败 → 打印详细堆栈，不改 DB

注意：`check_reinvite_card=True` 会做一次 Step 1.5 的重新邀约检查，虽然多一次 LLM 调用
     但更保险（防之前 Agent 尝试留下的取消卡片干扰）。
"""

import asyncio
import ctypes
import sys
import time as _time
import traceback
import uuid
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
    if len(sys.argv) < 5:
        print(__doc__)
        return 1

    name = sys.argv[1]
    date = sys.argv[2]
    start = sys.argv[3]
    end = sys.argv[4]

    print("=" * 60)
    print(f"手动补发面试卡片")
    print(f"候选人: {name}")
    print(f"面试时间: {date} {start} - {end}")
    print("=" * 60)
    print()

    # 延迟导入（load_dotenv 之后再 import，让 config 能读到 .env）
    import aiomysql
    from src.db.database import get_pool
    from src.perception.capture_windows import WindowsDesktopCapture
    from src.perception.analyzer import ScreenAnalyzer
    from src.interaction.mouse import HumanMouse
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.graph.runtime import init_runtime
    from src.graph.nodes import MAX_CANDIDATES_PER_SLOT

    pool = await get_pool()

    # ---------- Step A: 查候选人 ----------
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, boss_chat_name, position_name, status "
                "FROM candidates WHERE boss_chat_name = %s",
                (name,),
            )
            candidate = await cur.fetchone()

    if not candidate:
        print(f"❌ 未在数据库找到候选人 '{name}'")
        return 1

    print(f"[Step A] 候选人 id={candidate['id']}, 岗位='{candidate['position_name']}', 状态={candidate['status']}")

    # ---------- Step B: 查岗位 + 面试官 ----------
    position_name = candidate["position_name"]
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT hr_name FROM jd_positions WHERE title = %s AND is_active = 1",
                (position_name,),
            )
            jd = await cur.fetchone()

    if not jd or not jd.get("hr_name"):
        print(f"❌ 岗位 '{position_name}' 未配置负责 HR")
        return 1

    hr_name = jd["hr_name"]
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, name FROM interviewers WHERE name = %s AND is_active = 1",
                (hr_name,),
            )
            interviewer = await cur.fetchone()

    if not interviewer:
        print(f"❌ 面试官 '{hr_name}' 不存在或未启用")
        return 1

    interviewer_id = interviewer["id"]
    print(f"[Step B] 面试官: {interviewer['name']} (id={interviewer_id})")

    # ---------- Step C: 检查时段容量 ----------
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT COUNT(*) AS cnt FROM interview_slots "
                "WHERE interviewer_id = %s AND date = %s AND start_time = %s AND status = 'scheduled'",
                (interviewer_id, date, start),
            )
            row = await cur.fetchone()
            current_count = row["cnt"] if row else 0

    print(f"[Step C] 该时段当前已预约 {current_count} 人（上限 {MAX_CANDIDATES_PER_SLOT}）")
    if current_count >= MAX_CANDIDATES_PER_SLOT:
        print(f"❌ 时段已满，请换个时间")
        return 1

    # ---------- Step D: 初始化 navigator ----------
    print()
    print("[Step D] 初始化 navigator...")
    cap = WindowsDesktopCapture()
    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)
    init_runtime(navigator)  # send_interview_card 里的 push_heartbeat 会用到

    window = cap.find_window()
    if not window:
        print(f"❌ 未找到 BOSS 直聘窗口")
        return 1
    print(f"        BOSS 窗口: {window['width']}x{window['height']}")

    print(f"        激活 BOSS 窗口...")
    cap.activate_window()
    _time.sleep(1.5)

    # ---------- Step E: 发送面试卡片（真实发送）----------
    print()
    print(f"[Step E] 开始发送面试卡片（真实发送，非 dry_run）...")
    print(f"         请确保 BOSS 窗口里当前对话对象是 '{name}'，5 秒后开始")
    for i in range(5, 0, -1):
        print(f"         倒计时 {i}s ...", end="\r")
        _time.sleep(1)
    print(" " * 40)

    try:
        await navigator.send_interview_card(
            date, start, end,
            check_reinvite_card=True,  # 保守：有之前取消卡片则处理
            dry_run=False,
        )
        print(f"[Step E] ✓ 面试卡片发送成功")
    except Exception as e:
        print(f"[Step E] ❌ 发送失败: {type(e).__name__}: {e}")
        print()
        traceback.print_exc()
        print()
        print("⚠️ DB 未更新。请检查失败原因后重试。")
        return 1

    # ---------- Step F: 更新数据库（严格对齐 nodes.py 成功后的写入）----------
    print()
    print(f"[Step F] 更新数据库...")
    slot_id = str(uuid.uuid4())
    try:
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "INSERT INTO interview_slots (id, candidate_id, interviewer_id, date, start_time, end_time, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'scheduled')",
                    (slot_id, candidate["id"], interviewer_id, date, start, end),
                )
                await cur.execute(
                    "UPDATE candidates SET status = 'interview_card_sent', updated_at = NOW() WHERE id = %s",
                    (candidate["id"],),
                )
                await conn.commit()
        print(f"         ✓ interview_slots 插入完成 (slot_id={slot_id})")
        print(f"         ✓ candidates.status → interview_card_sent")
    except Exception as e:
        print(f"[Step F] ❌ DB 写入失败: {type(e).__name__}: {e}")
        traceback.print_exc()
        print()
        print("⚠️ 面试卡片已发出但 DB 未落地。请手动执行以下 SQL：")
        print(f"  INSERT INTO interview_slots (id, candidate_id, interviewer_id, date, start_time, end_time, status) "
              f"VALUES ('{slot_id}', {candidate['id']}, '{interviewer_id}', '{date}', '{start}', '{end}', 'scheduled');")
        print(f"  UPDATE candidates SET status = 'interview_card_sent' WHERE id = {candidate['id']};")
        return 1

    print()
    print("=" * 60)
    print(f"✓ 全部完成")
    print(f"候选人 {name} 已成功约面 {date} {start}-{end}")
    print(f"下次 Agent 扫描到 {name} 的未读时（候选人接受了面试邀请），会进入")
    print(f"interview_card_sent 分支自动检测并发送公司介绍。")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
