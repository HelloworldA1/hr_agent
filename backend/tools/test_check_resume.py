"""
单独测试 check_resume node（不启动 Agent 轮询）

用法：
  cd backend
  conda activate agent_env
  python tools/test_check_resume.py
"""
import asyncio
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
    from src.graph.nodes import check_resume

    # 初始化
    cap = DesktopCapture()
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 窗口")
        return

    print(f"BOSS 窗口: {window}")

    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)
    init_runtime(navigator)

    # 模拟 broadcast_log 输出到终端
    from src.api import ws
    original_broadcast = ws.broadcast_log

    async def print_log(level, msg):
        print(f"[{level}] {msg}")
        # 不发 WebSocket，只打印

    ws.broadcast_log = print_log

    # 构造 state
    state = {
        "candidate_id": "8edb1244-379e-4c6b-9749-4e08ef1c0a98",
        "boss_chat_name": "余哲铭",
        "position_name": "数据标注",
        "status": "waiting_for_resume",
    }

    print("\n=== 开始测试 check_resume ===\n")

    # 激活窗口
    cap.activate_window()
    await asyncio.sleep(0.5)

    result = await check_resume(state)
    print(f"\n=== 结果 ===\n{result}")


if __name__ == "__main__":
    asyncio.run(main())
