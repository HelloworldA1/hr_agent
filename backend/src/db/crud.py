"""
面试官 + 排期 + 候选人 CRUD 函数
"""

import uuid
from datetime import datetime, timedelta


# ============================================================
# 候选人 CRUD
# ============================================================


async def is_position_active(cur, position_name: str) -> bool:
    """检查岗位是否存在且激活"""
    if not position_name:
        return False
    await cur.execute(
        "SELECT id FROM jd_positions WHERE title = %s AND is_active = 1",
        (position_name,),
    )
    return await cur.fetchone() is not None


async def get_candidate_by_boss_name(cur, boss_chat_name):
    """
    按 BOSS 显示名查候选人

    输入:
      - cur: aiomysql DictCursor
      - boss_chat_name: str BOSS 上显示的名字
    返回: dict | None
    """
    await cur.execute(
        "SELECT * FROM candidates WHERE boss_chat_name = %s ORDER BY created_at DESC LIMIT 1",
        (boss_chat_name,),
    )
    return await cur.fetchone()


async def create_candidate(cur, boss_chat_name, position_name):
    """
    新建候选人记录

    输入:
      - cur: aiomysql DictCursor
      - boss_chat_name: str BOSS 显示名
      - position_name: str 岗位名（从扫描结果切分）
    返回: dict — 新创建的候选人记录
    """
    candidate_id = str(uuid.uuid4())
    await cur.execute(
        "INSERT INTO candidates (id, boss_chat_name, position_name, status) "
        "VALUES (%s, %s, %s, %s)",
        (candidate_id, boss_chat_name, position_name, "resume_unrequest"),
    )
    await cur.execute("SELECT * FROM candidates WHERE id = %s", (candidate_id,))
    return await cur.fetchone()


async def get_or_create_candidate(cur, boss_chat_name, position_name):
    """
    查找候选人，不存在则创建

    输入:
      - cur: aiomysql DictCursor
      - boss_chat_name: str
      - position_name: str
    返回: dict — 候选人记录
    """
    existing = await get_candidate_by_boss_name(cur, boss_chat_name)
    if existing:
        return existing
    return await create_candidate(cur, boss_chat_name, position_name)


async def update_candidate_status(cur, candidate_id, status, **extra):
    """
    更新候选人状态及附加字段

    输入:
      - cur: aiomysql DictCursor
      - candidate_id: str
      - status: str 新状态
      - **extra: 其他要更新的字段（如 resume_path, match_score 等）
    返回: None
    """
    fields = {"status": status}
    fields.update(extra)

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [candidate_id]
    await cur.execute(
        f"UPDATE candidates SET {set_clause}, updated_at = NOW() WHERE id = %s",
        values,
    )


async def list_candidates(cur, status_filter=None):
    """
    获取候选人列表（附带面试时间）

    输入:
      - cur: aiomysql DictCursor
      - status_filter: str | None
        - None 或 "all": 全部
        - "pending_approval": status = 'pending_approval'
        - "in_progress": status IN (resume_unrequest, waiting_for_resume, ...)
        - "completed": status IN (interview_scheduled, archived, rejected)
    返回: list[dict] — 每条记录额外包含 interview_date, interview_start_time, interview_end_time
    """
    from src.db.models import CandidateStatus

    base_sql = (
        "SELECT c.*, "
        "s.date AS interview_date, s.start_time AS interview_start_time, s.end_time AS interview_end_time "
        "FROM candidates c "
        "LEFT JOIN interview_slots s ON c.id = s.candidate_id AND s.status = 'scheduled' "
    )

    if status_filter is None or status_filter == "all":
        await cur.execute(base_sql + "ORDER BY c.updated_at DESC")
    elif status_filter == "pending_approval":
        await cur.execute(
            base_sql + "WHERE c.status = %s ORDER BY c.updated_at DESC",
            ("pending_approval",),
        )
    elif status_filter == "in_progress":
        statuses = [s.value for s in CandidateStatus.in_progress_statuses()]
        placeholders = ",".join(["%s"] * len(statuses))
        await cur.execute(
            base_sql + f"WHERE c.status IN ({placeholders}) ORDER BY c.updated_at DESC",
            statuses,
        )
    elif status_filter == "completed":
        statuses = [s.value for s in CandidateStatus.terminal_statuses()]
        placeholders = ",".join(["%s"] * len(statuses))
        await cur.execute(
            base_sql + f"WHERE c.status IN ({placeholders}) ORDER BY c.updated_at DESC",
            statuses,
        )
    else:
        await cur.execute(base_sql + "ORDER BY c.updated_at DESC")
    return await cur.fetchall()


async def get_dashboard_stats(cur):
    """
    Dashboard 统计：今日新增 / 待审批 / 已约面 / 进行中

    输入: cur — aiomysql DictCursor
    返回: dict — {"newToday": int, "pendingApproval": int, "interviewed": int, "inProgress": int}
    """
    from src.db.models import CandidateStatus

    await cur.execute(
        "SELECT COUNT(*) AS cnt FROM candidates WHERE created_at >= CURDATE()"
    )
    row = await cur.fetchone()
    new_today = row["cnt"]

    await cur.execute(
        "SELECT COUNT(*) AS cnt FROM candidates WHERE status = %s",
        ("pending_approval",),
    )
    row = await cur.fetchone()
    pending_approval = row["cnt"]

    await cur.execute(
        "SELECT COUNT(*) AS cnt FROM candidates WHERE status = %s",
        ("interview_scheduled",),
    )
    row = await cur.fetchone()
    interviewed = row["cnt"]

    in_progress = [s.value for s in CandidateStatus.in_progress_statuses() if s != CandidateStatus.PENDING_APPROVAL]
    placeholders = ",".join(["%s"] * len(in_progress))
    await cur.execute(
        f"SELECT COUNT(*) AS cnt FROM candidates WHERE status IN ({placeholders})",
        in_progress,
    )
    row = await cur.fetchone()
    in_progress_count = row["cnt"]

    return {
        "newToday": new_today,
        "pendingApproval": pending_approval,
        "interviewed": interviewed,
        "inProgress": in_progress_count,
    }


async def count_candidates_by_group(cur):
    """
    按分组统计候选人数量

    输入: cur — aiomysql DictCursor
    返回: dict — {"all": int, "pending_approval": int, "in_progress": int, "completed": int}
    """
    from src.db.models import CandidateStatus

    await cur.execute("SELECT COUNT(*) AS cnt FROM candidates")
    row = await cur.fetchone()
    all_count = row["cnt"]

    await cur.execute(
        "SELECT COUNT(*) AS cnt FROM candidates WHERE status = %s",
        ("pending_approval",),
    )
    row = await cur.fetchone()
    pending_count = row["cnt"]

    in_progress = [s.value for s in CandidateStatus.in_progress_statuses()]
    placeholders = ",".join(["%s"] * len(in_progress))
    await cur.execute(
        f"SELECT COUNT(*) AS cnt FROM candidates WHERE status IN ({placeholders})",
        in_progress,
    )
    row = await cur.fetchone()
    in_progress_count = row["cnt"]

    completed = [s.value for s in CandidateStatus.terminal_statuses()]
    placeholders = ",".join(["%s"] * len(completed))
    await cur.execute(
        f"SELECT COUNT(*) AS cnt FROM candidates WHERE status IN ({placeholders})",
        completed,
    )
    row = await cur.fetchone()
    completed_count = row["cnt"]

    return {
        "all": all_count,
        "pending_approval": pending_count,
        "in_progress": in_progress_count,
        "completed": completed_count,
    }


# ============================================================
# 面试官 CRUD
# ============================================================


async def list_interviewers(cur):
    """
    获取所有活跃面试官列表

    输入: cur — aiomysql DictCursor
    返回: list[dict] — 面试官列表，每项包含 id, name, title, department, color, is_active, created_at
    """
    await cur.execute(
        "SELECT id, name, title, department, color, is_active, created_at "
        "FROM interviewers WHERE is_active = 1 ORDER BY created_at ASC"
    )
    return await cur.fetchall()


async def create_interviewer(cur, name, title=None, department=None, color="#2563EB"):
    """
    新增面试官

    输入:
      - cur: aiomysql DictCursor
      - name: str (必填) 面试官姓名
      - title: str | None 职位
      - department: str | None 部门
      - color: str 日历显示颜色，默认蓝色
    返回: dict — 新创建的面试官记录，包含 id, name, title, department, color, is_active, created_at
    """
    interviewer_id = str(uuid.uuid4())
    await cur.execute(
        "INSERT INTO interviewers (id, name, title, department, color) "
        "VALUES (%s, %s, %s, %s, %s)",
        (interviewer_id, name, title, department, color),
    )
    await cur.execute(
        "SELECT id, name, title, department, color, is_active, created_at "
        "FROM interviewers WHERE id = %s",
        (interviewer_id,),
    )
    return await cur.fetchone()


async def delete_interviewer(cur, interviewer_id):
    """
    软删除面试官（标记 is_active=0）

    输入:
      - cur: aiomysql DictCursor
      - interviewer_id: str 面试官 ID
    返回: None
    副作用: 同时删除该面试官所有未来的排期记录
    """
    await cur.execute(
        "UPDATE interviewers SET is_active = 0 WHERE id = %s",
        (interviewer_id,),
    )
    today = datetime.now().strftime("%Y-%m-%d")
    await cur.execute(
        "DELETE FROM interviewer_availability WHERE interviewer_id = %s AND date >= %s",
        (interviewer_id, today),
    )


# ============================================================
# 排期 CRUD
# ============================================================


async def list_availability_by_interviewer(cur, interviewer_id, start_date, end_date):
    """
    获取某面试官在指定日期范围内的可用时段

    输入:
      - cur: aiomysql DictCursor
      - interviewer_id: str 面试官 ID
      - start_date: str "YYYY-MM-DD" 起始日期（含）
      - end_date: str "YYYY-MM-DD" 结束日期（含）
    返回: list[dict] — 排期列表，每项包含 id, interviewer_id, date, start_time, end_time, created_at
    """
    await cur.execute(
        "SELECT id, interviewer_id, date, start_time, end_time, created_at "
        "FROM interviewer_availability "
        "WHERE interviewer_id = %s AND date >= %s AND date <= %s "
        "ORDER BY date ASC, start_time ASC",
        (interviewer_id, start_date, end_date),
    )
    return await cur.fetchall()


async def batch_add_availability(cur, interviewer_id, slots):
    """
    批量添加面试官可用时段

    输入:
      - cur: aiomysql DictCursor
      - interviewer_id: str 面试官 ID
      - slots: list[dict] 每项包含 { "date": "YYYY-MM-DD", "start_time": "HH:mm", "end_time": "HH:mm" }
    返回: list[dict] — 新增的排期记录列表，每项包含 id, interviewer_id, date, start_time, end_time, created_at
    去重: 如果相同 (interviewer_id, date, start_time, end_time) 已存在则跳过
    """
    created = []
    for slot in slots:
        await cur.execute(
            "SELECT id FROM interviewer_availability "
            "WHERE interviewer_id = %s AND date = %s AND start_time = %s AND end_time = %s",
            (interviewer_id, slot["date"], slot["start_time"], slot["end_time"]),
        )
        existing = await cur.fetchone()
        if existing:
            continue

        slot_id = str(uuid.uuid4())
        await cur.execute(
            "INSERT INTO interviewer_availability (id, interviewer_id, date, start_time, end_time) "
            "VALUES (%s, %s, %s, %s, %s)",
            (slot_id, interviewer_id, slot["date"], slot["start_time"], slot["end_time"]),
        )
        await cur.execute(
            "SELECT id, interviewer_id, date, start_time, end_time, created_at "
            "FROM interviewer_availability WHERE id = %s",
            (slot_id,),
        )
        record = await cur.fetchone()
        created.append(record)

    return created


async def delete_availability(cur, availability_id):
    """
    删除单条排期记录

    输入:
      - cur: aiomysql DictCursor
      - availability_id: str 排期记录 ID
    返回: None
    """
    await cur.execute(
        "DELETE FROM interviewer_availability WHERE id = %s",
        (availability_id,),
    )


# ============================================================
# 日历周视图（聚合查询）
# ============================================================


async def get_week_calendar(cur, start_date):
    """
    获取某周的完整日历数据（面试官可用时段 + 已约面试）

    输入:
      - cur: aiomysql DictCursor
      - start_date: str "YYYY-MM-DD" 周一日期
    返回: dict 包含两个 key：
      - "availability": list[dict] 每项包含 id, interviewer_id, interviewer_name, interviewer_color, date, start_time, end_time
      - "interviews": list[dict] 每项包含 id, candidate_id, candidate_name, interviewer_id, interviewer_name, date, start_time, end_time, status
    计算: end_date = start_date + 6天（整周 周一到周日）
    """
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = start + timedelta(days=6)
    end_date = end.strftime("%Y-%m-%d")

    # 可用时段 JOIN 面试官信息
    await cur.execute(
        "SELECT a.id, a.interviewer_id, i.name AS interviewer_name, i.color AS interviewer_color, "
        "a.date, a.start_time, a.end_time "
        "FROM interviewer_availability a "
        "JOIN interviewers i ON a.interviewer_id = i.id "
        "WHERE a.date >= %s AND a.date <= %s AND i.is_active = 1 "
        "ORDER BY a.date ASC, a.start_time ASC",
        (start_date, end_date),
    )
    availability = await cur.fetchall()

    # 已预约面试 JOIN 候选人 + 面试官
    await cur.execute(
        "SELECT s.id, s.candidate_id, c.boss_chat_name AS candidate_name, "
        "s.interviewer_id, i.name AS interviewer_name, "
        "s.date, s.start_time, s.end_time, s.status "
        "FROM interview_slots s "
        "JOIN interviewers i ON s.interviewer_id = i.id "
        "JOIN candidates c ON s.candidate_id = c.id "
        "WHERE s.date >= %s AND s.date <= %s AND s.status = 'scheduled' "
        "ORDER BY s.date ASC, s.start_time ASC",
        (start_date, end_date),
    )
    interviews = await cur.fetchall()

    return {"availability": availability, "interviews": interviews}


# ============================================================
# 岗位 CRUD
# ============================================================


async def list_positions(cur):
    """
    获取所有活跃岗位列表

    输入: cur — aiomysql DictCursor
    返回: list[dict] — 岗位列表，每项包含 id, title, department, location, salary_range,
          education_req, min_experience, max_experience, required_skills, preferred_skills,
          description, hr_name, resume_request_intro, resume_intro_customized,
          is_active, created_at, updated_at
    说明: required_skills 和 preferred_skills 存储为 JSON 数组，查询后为 Python list
    """
    await cur.execute(
        "SELECT id, title, department, location, salary_range, education_req, "
        "min_experience, max_experience, required_skills, preferred_skills, "
        "description, hr_name, auto_schedule_interview, interview_schedule, "
        "resume_request_intro, resume_intro_customized, "
        "auto_reject_low_score, interview_mode, "
        "is_active, created_at, updated_at "
        "FROM jd_positions ORDER BY is_active DESC, created_at DESC"
    )
    return await cur.fetchall()


async def get_position(cur, position_id):
    """
    获取单个岗位详情

    输入:
      - cur: aiomysql DictCursor
      - position_id: str 岗位 ID
    返回: dict | None — 岗位记录，字段同 list_positions
    """
    await cur.execute(
        "SELECT id, title, department, location, salary_range, education_req, "
        "min_experience, max_experience, required_skills, preferred_skills, "
        "description, hr_name, auto_schedule_interview, interview_schedule, "
        "resume_request_intro, resume_intro_customized, "
        "auto_reject_low_score, interview_mode, "
        "is_active, created_at, updated_at "
        "FROM jd_positions WHERE id = %s",
        (position_id,),
    )
    return await cur.fetchone()


def _generate_position_id(title):
    """
    根据岗位名称生成 slug 风格 ID

    输入: title — 岗位名称（中英文均可）
    返回: str — 小写下划线分隔的 ID，如 "python后端开发" → "python_hou_duan_kai_fa"
    逻辑: 英文字母数字保留并小写，中文字符用拼音首字母，空格/符号转下划线，去重下划线
    """
    import re
    slug = title.lower().strip()
    slug = re.sub(r'[^\w一-鿿]+', '_', slug)
    slug = re.sub(r'_+', '_', slug).strip('_')
    if not slug:
        slug = str(uuid.uuid4())[:8]
    return slug


async def create_position(cur, data):
    """
    创建岗位

    输入:
      - cur: aiomysql DictCursor
      - data: dict 包含以下字段
        - title: str (必填) 岗位名称
        - department: str | None 部门
        - location: str | None 工作地点
        - salary_range: str | None 薪资范围
        - education_req: str | None 学历要求
        - min_experience: float | None 最低经验年限
        - max_experience: float | None 最高经验年限
        - required_skills: list[str] | None 必备技能
        - preferred_skills: list[str] | None 加分技能
        - description: str | None 岗位描述
        - hr_name: str | None 负责 HR
    返回: dict — 新建岗位的完整记录
    ID生成: 基于 title 自动生成 slug，若冲突则追加数字后缀
    """
    import json

    position_id = _generate_position_id(data["title"])

    # 检查 ID 冲突，自动追加后缀
    await cur.execute("SELECT id FROM jd_positions WHERE id = %s", (position_id,))
    if await cur.fetchone():
        suffix = 2
        while True:
            candidate_id = f"{position_id}_{suffix}"
            await cur.execute("SELECT id FROM jd_positions WHERE id = %s", (candidate_id,))
            if not await cur.fetchone():
                position_id = candidate_id
                break
            suffix += 1

    required_skills = json.dumps(data.get("required_skills") or [], ensure_ascii=False)
    preferred_skills = json.dumps(data.get("preferred_skills") or [], ensure_ascii=False)
    auto_schedule = 1 if data.get("auto_schedule_interview") else 0
    interview_schedule = json.dumps(data.get("interview_schedule") or [], ensure_ascii=False)
    auto_reject = 1 if data.get("auto_reject_low_score", True) else 0

    # 简历话术：新建时如果传了自定义值，标记 customized=1；否则用默认模板（占位符替换为岗位名）
    provided_intro = data.get("resume_request_intro")
    if provided_intro is not None and str(provided_intro).strip():
        resume_intro = str(provided_intro).strip()
        resume_customized = 1
    else:
        resume_intro = f"您好！感谢您对{data['title']}岗位的关注，麻烦您发一份简历（pdf格式），我这边帮您评估一下～"
        resume_customized = 0

    # 面试形式：默认 offline；显式传 'online' 才走线上
    interview_mode = data.get("interview_mode") or "offline"
    if interview_mode not in ("offline", "online"):
        interview_mode = "offline"

    await cur.execute(
        "INSERT INTO jd_positions (id, title, department, location, salary_range, "
        "education_req, min_experience, max_experience, required_skills, preferred_skills, "
        "description, hr_name, auto_schedule_interview, interview_schedule, "
        "resume_request_intro, resume_intro_customized, auto_reject_low_score, interview_mode) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            position_id,
            data["title"],
            data.get("department"),
            data.get("location"),
            data.get("salary_range"),
            data.get("education_req"),
            data.get("min_experience"),
            data.get("max_experience"),
            required_skills,
            preferred_skills,
            data.get("description"),
            data.get("hr_name"),
            auto_schedule,
            interview_schedule,
            resume_intro,
            resume_customized,
            auto_reject,
            interview_mode,
        ),
    )
    return await get_position(cur, position_id)


async def update_position(cur, position_id, data):
    """
    更新岗位信息（部分更新）

    输入:
      - cur: aiomysql DictCursor
      - position_id: str 岗位 ID
      - data: dict 只包含需要更新的字段，字段名同 create_position
    返回: dict — 更新后的完整岗位记录
    说明:
      - required_skills / preferred_skills 传入时自动 JSON 序列化
      - resume_request_intro 传入时自动置 resume_intro_customized=1（"用户改过"标记）
        除非同时显式传入 resume_intro_customized（用于"恢复默认"等场景）
    """
    import json

    allowed = {
        "title", "department", "location", "salary_range", "education_req",
        "min_experience", "max_experience", "required_skills", "preferred_skills",
        "description", "hr_name", "auto_schedule_interview", "interview_schedule",
        "resume_request_intro", "resume_intro_customized",
        "auto_reject_low_score", "interview_mode",
    }
    updates = {}
    for key, val in data.items():
        if key in allowed and val is not None:
            if key in ("required_skills", "preferred_skills", "interview_schedule") and isinstance(val, list):
                updates[key] = json.dumps(val, ensure_ascii=False)
            elif key == "auto_schedule_interview":
                updates[key] = 1 if val else 0
            elif key == "auto_reject_low_score":
                updates[key] = 1 if val else 0
            elif key == "resume_intro_customized":
                updates[key] = 1 if val else 0
            elif key == "interview_mode":
                updates[key] = val if val in ("offline", "online") else "offline"
            else:
                updates[key] = val

    # 传入 resume_request_intro 但未显式指定 customized → 自动标记为已自定义
    if "resume_request_intro" in updates and "resume_intro_customized" not in updates:
        updates["resume_intro_customized"] = 1

    if not updates:
        return await get_position(cur, position_id)

    set_clause = ", ".join(f"{k} = %s" for k in updates)
    values = list(updates.values()) + [position_id]
    await cur.execute(
        f"UPDATE jd_positions SET {set_clause} WHERE id = %s",
        values,
    )
    return await get_position(cur, position_id)


# ------------------------------------------------------------------
# app_settings 全局设置
# ------------------------------------------------------------------

async def get_setting(cur, key: str) -> str | None:
    await cur.execute("SELECT `value` FROM app_settings WHERE `key` = %s", (key,))
    row = await cur.fetchone()
    if row:
        return row["value"] if isinstance(row, dict) else row[0]
    return None


async def set_setting(cur, key: str, value: str) -> None:
    await cur.execute(
        "INSERT INTO app_settings (`key`, `value`) VALUES (%s, %s) "
        "ON DUPLICATE KEY UPDATE `value` = VALUES(`value`)",
        (key, value),
    )


async def delete_position(cur, position_id):
    """
    软删除岗位（标记 is_active=0）

    输入:
      - cur: aiomysql DictCursor
      - position_id: str 岗位 ID
    返回: None
    """
    await cur.execute(
        "UPDATE jd_positions SET is_active = 0 WHERE id = %s",
        (position_id,),
    )
