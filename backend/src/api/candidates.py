"""
候选人管理模块 API 路由

提供候选人列表查询接口，前端 Candidates 页面使用。

接口概览:
  GET /api/candidates?status=all|pending_approval|in_progress|completed
  GET /api/resumes/{candidate_id}  — 返回简历 PDF 文件
  GET /api/reports/{candidate_id}  — 返回评估报告 Markdown 原文
"""

import os
from datetime import datetime
from decimal import Decimal
from typing import Optional

import aiomysql
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from src.db import crud
from src.db.database import get_pool

router = APIRouter()


@router.get("/api/stats")
async def get_stats():
    """Dashboard 统计卡片数据"""
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            stats = await crud.get_dashboard_stats(cur)
    return stats


@router.get("/api/candidates")
async def get_candidates(status: Optional[str] = None):
    """
    获取候选人列表

    查询参数:
      - status: all(默认) | pending_approval | in_progress | completed
    返回:
      {
        "data": [CandidateObject, ...],
        "counts": {"all": int, "pending_approval": int, "in_progress": int, "completed": int}
      }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.list_candidates(cur, status)
            counts = await crud.count_candidates_by_group(cur)
    return {"data": _serialize_list(data), "counts": counts}


@router.get("/api/resumes/{candidate_id}")
async def get_resume(candidate_id: str):
    """返回候选人简历 PDF 文件，浏览器直接预览"""
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT resume_path FROM candidates WHERE id = %s", (candidate_id,))
            row = await cur.fetchone()

    if not row or not row.get("resume_path"):
        raise HTTPException(status_code=404, detail="简历未找到")

    resume_path = row["resume_path"]
    if not os.path.isfile(resume_path):
        raise HTTPException(status_code=404, detail="简历文件不存在")

    return FileResponse(resume_path, media_type="application/pdf", content_disposition_type="inline")


@router.get("/api/reports/{candidate_id}")
async def get_report(candidate_id: str):
    """返回候选人评估报告，渲染为 HTML 页面"""
    import markdown

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT match_report_path FROM candidates WHERE id = %s", (candidate_id,))
            row = await cur.fetchone()

    if not row or not row.get("match_report_path"):
        raise HTTPException(status_code=404, detail="评估报告未找到")

    report_path = row["match_report_path"]
    if not os.path.isfile(report_path):
        raise HTTPException(status_code=404, detail="报告文件不存在")

    with open(report_path, "r", encoding="utf-8") as f:
        md_content = f.read()

    html_body = markdown.markdown(md_content, extensions=["tables", "fenced_code"])

    html_page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>简历评估报告</title>
<style>
body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    max-width: 800px;
    margin: 40px auto;
    padding: 0 20px;
    color: #1e293b;
    line-height: 1.7;
}}
h1 {{ color: #0f172a; border-bottom: 2px solid #e2e8f0; padding-bottom: 12px; }}
h2 {{ color: #1e40af; margin-top: 32px; }}
h3 {{ color: #334155; margin-top: 24px; }}
table {{
    width: 100%;
    border-collapse: collapse;
    margin: 16px 0;
    font-size: 14px;
}}
th, td {{
    border: 1px solid #e2e8f0;
    padding: 10px 14px;
    text-align: left;
}}
th {{
    background: #f1f5f9;
    font-weight: 600;
    color: #475569;
}}
tr:hover td {{ background: #f8fafc; }}
ul {{ padding-left: 20px; }}
li {{ margin: 4px 0; }}
</style>
</head>
<body>
{html_body}
</body>
</html>"""

    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html_page)


def _serialize(row):
    if row is None:
        return None
    result = dict(row)
    for key, val in result.items():
        if isinstance(val, datetime):
            result[key] = val.strftime("%Y-%m-%d %H:%M:%S")
        elif hasattr(val, "isoformat"):
            result[key] = val.isoformat()
        elif isinstance(val, Decimal):
            result[key] = float(val)
    return result


def _serialize_list(rows):
    return [_serialize(r) for r in rows]


class UpdateStatusRequest(BaseModel):
    status: str


@router.put("/api/candidates/{candidate_id}/status")
async def update_candidate_status(candidate_id: str, body: UpdateStatusRequest):
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT id FROM candidates WHERE id = %s", (candidate_id,))
            row = await cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="候选人不存在")
            await cur.execute(
                "UPDATE candidates SET status = %s, updated_at = NOW() WHERE id = %s",
                (body.status, candidate_id),
            )
            await conn.commit()
    return {"ok": True}
