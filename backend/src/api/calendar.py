"""
面试日历模块 API 路由

提供面试官管理、排期管理、周日历聚合数据等接口。
所有接口挂载于 /api 前缀下。

接口概览:
  GET    /api/interviewers                         — 获取面试官列表
  POST   /api/interviewers                         — 添加面试官
  DELETE /api/interviewers/{id}                    — 软删除面试官
  GET    /api/interviewers/{id}/availability       — 获取面试官排期
  POST   /api/interviewers/{id}/availability/batch — 批量添加排期
  DELETE /api/availability/{id}                    — 删除单条排期
  GET    /api/calendar/week                        — 获取周日历聚合数据
"""

from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.db.database import get_pool
from src.db import crud

import aiomysql

router = APIRouter()


# ============================================================
# 请求体模型
# ============================================================


class CreateInterviewerRequest(BaseModel):
    """
    添加面试官请求体

    字段:
      - name: str (必填) 面试官姓名
      - title: str | None 职位名称
      - department: str | None 所属部门
      - color: str | None 日历颜色标识，默认蓝色
    """
    name: str
    title: Optional[str] = None
    department: Optional[str] = None
    color: Optional[str] = "#2563EB"


class AvailabilitySlot(BaseModel):
    """
    单个排期时段

    字段:
      - date: str "YYYY-MM-DD" 日期
      - start_time: str "HH:mm" 开始时间
      - end_time: str "HH:mm" 结束时间
    """
    date: str
    start_time: str
    end_time: str


class BatchAvailabilityRequest(BaseModel):
    """
    批量添加排期请求体

    字段:
      - slots: list[AvailabilitySlot] 时段数组
    """
    slots: List[AvailabilitySlot]


# ============================================================
# 面试官接口
# ============================================================


@router.get("/api/interviewers")
async def get_interviewers():
    """
    获取面试官列表

    功能: 返回所有活跃（is_active=1）的面试官
    输入: 无
    返回: { "data": [ { id, name, title, department, color, is_active, created_at }, ... ] }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.list_interviewers(cur)
    return {"data": _serialize_list(data)}


@router.post("/api/interviewers", status_code=201)
async def add_interviewer(req: CreateInterviewerRequest):
    """
    添加面试官

    功能: 创建一个新的面试官记录
    输入: CreateInterviewerRequest { name, title?, department?, color? }
    返回: { "data": { id, name, title, department, color, is_active, created_at } }
    异常: 400 — name 为空
    """
    if not req.name or not req.name.strip():
        raise HTTPException(status_code=400, detail="name is required")

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.create_interviewer(
                cur, req.name.strip(), req.title, req.department, req.color
            )
    return {"data": _serialize(data)}


@router.delete("/api/interviewers/{interviewer_id}")
async def remove_interviewer(interviewer_id: str):
    """
    软删除面试官

    功能: 将面试官 is_active 标记为 0，同时清理其未来排期
    输入: 路径参数 interviewer_id
    返回: { "message": "ok" }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await crud.delete_interviewer(cur, interviewer_id)
    return {"message": "ok"}


# ============================================================
# 排期接口
# ============================================================


@router.get("/api/interviewers/{interviewer_id}/availability")
async def get_availability(interviewer_id: str, start_date: str, end_date: str):
    """
    获取面试官排期

    功能: 查询某面试官在日期范围内的可用时段
    输入:
      - 路径参数: interviewer_id
      - 查询参数: start_date (YYYY-MM-DD), end_date (YYYY-MM-DD)
    返回: { "data": [ { id, interviewer_id, date, start_time, end_time, created_at }, ... ] }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.list_availability_by_interviewer(
                cur, interviewer_id, start_date, end_date
            )
    return {"data": _serialize_list(data)}


@router.post("/api/interviewers/{interviewer_id}/availability/batch", status_code=201)
async def add_availability_batch(interviewer_id: str, req: BatchAvailabilityRequest):
    """
    批量添加排期

    功能: 为面试官批量添加可用时段，自动跳过重复记录
    输入:
      - 路径参数: interviewer_id
      - 请求体: BatchAvailabilityRequest { slots: [ { date, start_time, end_time }, ... ] }
    返回: { "data": [ { id, interviewer_id, date, start_time, end_time, created_at }, ... ] }
    异常: 400 — slots 为空
    """
    if not req.slots:
        raise HTTPException(status_code=400, detail="slots cannot be empty")

    slots_dicts = [s.model_dump() for s in req.slots]
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.batch_add_availability(cur, interviewer_id, slots_dicts)
    return {"data": _serialize_list(data)}


@router.delete("/api/availability/{availability_id}")
async def remove_availability(availability_id: str):
    """
    删除单条排期

    功能: 删除指定 ID 的排期记录
    输入: 路径参数 availability_id
    返回: { "message": "ok" }
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await crud.delete_availability(cur, availability_id)
    return {"message": "ok"}


# ============================================================
# 日历聚合接口
# ============================================================


@router.get("/api/calendar/week")
async def get_week_calendar(start_date: str):
    """
    获取周日历数据

    功能: 一次返回整周所有面试官可用时段 + 已预约面试
    输入: 查询参数 start_date (YYYY-MM-DD) — 周一日期
    返回: {
      "availability": [ { id, interviewer_id, interviewer_name, interviewer_color, date, start_time, end_time }, ... ],
      "interviews": [ { id, candidate_id, candidate_name, interviewer_id, interviewer_name, date, start_time, end_time, status }, ... ]
    }
    说明: 后端根据 start_date 自动计算 end_date = start_date + 6 天
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            data = await crud.get_week_calendar(cur, start_date)

    return {
        "availability": _serialize_list(data["availability"]),
        "interviews": _serialize_list(data["interviews"]),
    }


# ============================================================
# 工具函数
# ============================================================


def _serialize(row):
    """将单条数据库记录中的 date/datetime 转为字符串"""
    if row is None:
        return None
    result = dict(row)
    for key, val in result.items():
        if isinstance(val, datetime):
            result[key] = val.strftime("%Y-%m-%d %H:%M:%S")
        elif hasattr(val, "isoformat"):
            result[key] = val.isoformat()
    return result


def _serialize_list(rows):
    """将多条数据库记录列表序列化"""
    return [_serialize(r) for r in rows]
