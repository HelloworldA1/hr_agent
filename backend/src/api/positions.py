"""
岗位管理模块 API 路由

提供招聘岗位（JD）的增删改查接口。
Agent 匹配候选人时从活跃岗位列表中选取 JD 进行匹配。

接口概览:
  GET    /api/positions          — 获取活跃岗位列表
  POST   /api/positions          — 创建岗位
  PUT    /api/positions/{id}     — 更新岗位信息
  DELETE /api/positions/{id}     — 软删除岗位
"""

import json
from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.db.database import get_pool
from src.db import crud

import aiomysql

router = APIRouter()


# ============================================================
# 请求体模型
# ============================================================


class CreatePositionRequest(BaseModel):
    """
    创建岗位请求体

    字段:
      - title: str (必填) 岗位名称
      - department: str | None 部门
      - location: str | None 工作地点
      - salary_range: str | None 薪资范围，如 "25-40K"
      - education_req: str | None 学历要求（不限/大专/本科/硕士/博士）
      - min_experience: float | None 最低经验年限
      - max_experience: float | None 最高经验年限
      - required_skills: list[str] | None 必备技能
      - preferred_skills: list[str] | None 加分技能
      - description: str | None 岗位描述
      - hr_name: str | None 负责 HR
      - auto_schedule_interview: bool 是否由 Agent 自动约面
      - interview_schedule: list[dict] | None 固定面试时间段
    """
    title: str
    department: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    education_req: Optional[str] = None
    min_experience: Optional[float] = None
    max_experience: Optional[float] = None
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    description: Optional[str] = None
    hr_name: Optional[str] = None
    auto_schedule_interview: Optional[bool] = False
    interview_schedule: Optional[List[dict]] = None
    auto_reject_low_score: Optional[bool] = True
    resume_request_intro: Optional[str] = None  # 用户自定义话术；空则用默认
    interview_mode: Optional[str] = "offline"   # 面试形式：offline | online


class UpdatePositionRequest(BaseModel):
    """
    更新岗位请求体（所有字段可选，只传需要修改的）

    字段同 CreatePositionRequest
    """
    title: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    salary_range: Optional[str] = None
    education_req: Optional[str] = None
    min_experience: Optional[float] = None
    max_experience: Optional[float] = None
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    description: Optional[str] = None
    hr_name: Optional[str] = None
    auto_schedule_interview: Optional[bool] = None
    interview_schedule: Optional[List[dict]] = None
    auto_reject_low_score: Optional[bool] = None
    resume_request_intro: Optional[str] = None
    resume_intro_customized: Optional[bool] = None  # 显式传 False 可恢复默认标记
    interview_mode: Optional[str] = None  # 面试形式：offline | online


# ============================================================
# 接口
# ============================================================


@router.get("/api/positions")
async def get_positions():
    """
    获取岗位列表

    功能: 返回所有活跃（is_active=1）岗位
    输入: 无
    返回: { "data": [ PositionObject, ... ] }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.list_positions(cur)
    return {"data": _serialize_list(data)}


@router.post("/api/positions", status_code=201)
async def create_position(req: CreatePositionRequest):
    """
    创建岗位

    功能: 新增一个招聘岗位，ID 基于 title 自动生成
    输入: CreatePositionRequest { title (必填), department?, location?, ... }
    返回: { "data": PositionObject }
    异常: 400 — title 为空
    """
    if not req.title or not req.title.strip():
        raise HTTPException(status_code=400, detail="title is required")

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.create_position(cur, req.model_dump())
    return {"data": _serialize(data)}


@router.put("/api/positions/{position_id}")
async def update_position(position_id: str, req: UpdatePositionRequest):
    """
    更新岗位信息

    功能: 部分更新，只修改传入的字段
    输入:
      - 路径参数: position_id
      - 请求体: UpdatePositionRequest（所有字段可选）
    返回: { "data": PositionObject }
    异常: 404 — 岗位不存在
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            existing = await crud.get_position(cur, position_id)
            if not existing:
                raise HTTPException(status_code=404, detail="position not found")
            # 用 exclude_unset=True 只保留客户端明确传的字段，
            # 允许 resume_intro_customized=False 这种"显式设为假值"的场景（恢复默认）
            update_data = req.model_dump(exclude_unset=True)
            data = await crud.update_position(cur, position_id, update_data)
    return {"data": _serialize(data)}


@router.delete("/api/positions/{position_id}")
async def delete_position(position_id: str):
    """
    软删除岗位

    功能: 将岗位 is_active 标记为 0
    输入: 路径参数 position_id
    返回: { "message": "ok" }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await crud.delete_position(cur, position_id)
    return {"message": "ok"}


@router.put("/api/positions/{position_id}/restore")
async def restore_position(position_id: str):
    """
    恢复已删除的岗位

    功能: 将岗位 is_active 标记为 1
    输入: 路径参数 position_id
    返回: { "message": "ok" }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "UPDATE jd_positions SET is_active = 1, updated_at = NOW() WHERE id = %s",
                (position_id,),
            )
    return {"message": "ok"}


# ============================================================
# 工具函数
# ============================================================


def _serialize(row):
    """将单条数据库记录中的 date/datetime/Decimal 转为 JSON 可序列化类型"""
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
        elif isinstance(val, str) and key in ("required_skills", "preferred_skills", "interview_schedule"):
            try:
                result[key] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                result[key] = []
    if "auto_schedule_interview" in result:
        result["auto_schedule_interview"] = bool(result["auto_schedule_interview"])
    if "auto_reject_low_score" in result:
        result["auto_reject_low_score"] = bool(result["auto_reject_low_score"])
    return result


def _serialize_list(rows):
    """将多条数据库记录列表序列化"""
    return [_serialize(r) for r in rows]
