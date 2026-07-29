"""
一次性脚本：对所有有简历的候选人，用 LLM 重新解析 PDF 提取 phone，写入 DB。
运行方式：cd backend && python tools/backfill_phone.py
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.llm.client import LLMClient
from src.llm.prompts import PARSE_RESUME_PROMPT
from src.resume.parser import extract_text
from src.db.database import get_pool


async def main():
    pool = await get_pool()
    llm = LLMClient()

    # 查询所有有简历文件的候选人
    async with pool.acquire() as conn:
        import aiomysql
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, boss_chat_name, resume_path FROM candidates "
                "WHERE resume_path IS NOT NULL AND (phone IS NULL OR phone = '')"
            )
            rows = await cur.fetchall()

    print(f"共 {len(rows)} 位候选人需要提取 phone")

    for i, row in enumerate(rows, 1):
        candidate_id = row["id"]
        name = row["boss_chat_name"]
        resume_path = row["resume_path"]

        if not os.path.exists(resume_path):
            print(f"[{i}/{len(rows)}] {name} - 文件不存在: {resume_path}")
            continue

        print(f"[{i}/{len(rows)}] {name} - 正在提取...")

        # OCR 提取文本
        try:
            resume_text = extract_text(resume_path)
        except Exception as e:
            print(f"  OCR 失败: {e}")
            continue

        if not resume_text.strip():
            print(f"  文本为空，跳过")
            continue

        # LLM 解析
        prompt = PARSE_RESUME_PROMPT.format(resume_text=resume_text)
        try:
            raw = llm.chat(prompt)
        except Exception as e:
            print(f"  LLM 调用失败: {e}")
            continue

        # 解析 JSON
        try:
            import re
            import json_repair
            cleaned = raw.strip()
            match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
            if match:
                cleaned = match.group(1).strip()
            resume_data = json_repair.loads(cleaned)
        except Exception as e:
            print(f"  JSON 解析失败: {e}")
            continue

        phone = resume_data.get("phone")
        if not phone:
            print(f"  未提取到 phone")
            continue

        # 写入 DB
        async with pool.acquire() as conn:
            import aiomysql
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET phone = %s, resume_data = %s WHERE id = %s",
                    (phone, json.dumps(resume_data, ensure_ascii=False), candidate_id)
                )

        print(f"  phone: {phone}")

    from src.db.database import close_pool
    await close_pool()
    print("完成")


if __name__ == "__main__":
    asyncio.run(main())
