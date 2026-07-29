"""
单独测试 parse_and_score（不启动 Agent）

前提：余哲铭 status=resume_downloaded，resume_path 已有值

测试流程：
  1. PDF 提取文本
  2. LLM 结构化解析简历
  3. 查询 JD
  4. LLM 逐条打分
  5. 生成 Markdown 评估报告
  6. 更新 DB

用法：
  cd backend
  conda activate agent_env
  python tools/test_parse_and_score.py
"""
import asyncio
import sys

sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()

CANDIDATE_ID = "8edb1244-379e-4c6b-9749-4e08ef1c0a98"
BOSS_CHAT_NAME = "余哲铭"


async def main():
    from src.graph.nodes import parse_and_score
    from src.api import ws

    # mock broadcast_log
    async def print_log(level, msg):
        print(f"[{level}] {msg}")
    ws.broadcast_log = print_log

    state = {
        "candidate_id": CANDIDATE_ID,
        "boss_chat_name": BOSS_CHAT_NAME,
        "position_name": "数据标注",
        "status": "resume_downloaded",
    }

    print("\n=== 开始测试 parse_and_score ===\n")
    result = await parse_and_score(state)
    print(f"\n=== 结果 ===")
    print(f"  status: {result.get('status')}")
    print(f"  match_score: {result.get('match_score')}")
    print(f"  recommendation: {result.get('recommendation')}")

    # 检查报告文件
    import os
    report_path = os.path.join("data", "reports", f"{CANDIDATE_ID}.md")
    if os.path.isfile(report_path):
        print(f"\n=== 评估报告 ({report_path}) ===\n")
        with open(report_path, "r") as f:
            print(f.read())
    else:
        print(f"\n报告文件未生成: {report_path}")


if __name__ == "__main__":
    asyncio.run(main())
