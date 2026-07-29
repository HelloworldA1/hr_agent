"""
测试脚本：对 DB 中所有评分为 C/D 的候选人，在 BOSS「全部」列表中找到并点击「不合适」。

用法：
  cd backend
  conda activate agent_env
  python tools/test_click_not_suitable.py
"""
import asyncio
import random
import sys

sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()


async def main():
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.mouse import HumanMouse
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.perception.analyzer import ScreenAnalyzer
    from src.perception.capture import DesktopCapture
    from src.graph.runtime import init_runtime
    from src.db.database import get_pool, close_pool
    import aiomysql

    # 初始化组件
    cap = DesktopCapture()
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口，请先打开 BOSS 直聘桌面客户端")
        return

    print(f"BOSS 窗口: {window}")

    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)
    init_runtime(navigator)

    # 查询 DB 中评分为 C/D 且未被拒绝的候选人
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, boss_chat_name, recommendation, status "
                "FROM candidates "
                "WHERE recommendation IN ('C', 'D') "
                "AND status NOT IN ('rejected', 'archived', 'invalid') "
                "ORDER BY created_at DESC"
            )
            candidates = await cur.fetchall()

    if not candidates:
        print("没有需要处理的 C/D 候选人")
        await close_pool()
        return

    print(f"\n共 {len(candidates)} 位 C/D 候选人待处理：")
    for i, c in enumerate(candidates, 1):
        print(f"  {i}. {c['boss_chat_name']} (评分: {c['recommendation']}, 状态: {c['status']})")

    print("\n3 秒后开始操作，请确保 BOSS 直聘在前台...\n")
    await asyncio.sleep(3)

    # 激活 BOSS 窗口
    cap.activate_window()
    await asyncio.sleep(1)

    success = 0
    failed = 0

    for i, c in enumerate(candidates, 1):
        name = c["boss_chat_name"]
        candidate_id = c["id"]
        print(f"[{i}/{len(candidates)}] {name} (评分: {c['recommendation']}) — 在全部列表中查找...")

        # 在「全部」列表中找到并点击该候选人
        result = await navigator.click_candidate_in_all(name)

        if result == "defer":
            print(f"  ✗ 未在全部列表中找到 {name}，跳过")
            failed += 1
            continue

        # 点击「不合适」
        print(f"  找到 {name}，点击「不合适」...")
        await navigator.click_not_suitable_button()

        # 更新 DB 状态
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET status = 'rejected', updated_at = NOW() WHERE id = %s",
                    (candidate_id,)
                )

        print(f"  ✓ 已标记为不合适")
        success += 1

        # 候选人之间的随机延时
        if i < len(candidates):
            delay = random.uniform(3, 8)
            print(f"  等待 {delay:.1f}s 后处理下一位...")
            await asyncio.sleep(delay)

    await close_pool()
    print(f"\n=== 完成 ===")
    print(f"成功: {success}, 失败: {failed}, 共: {len(candidates)}")


if __name__ == "__main__":
    asyncio.run(main())
