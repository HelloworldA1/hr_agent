import asyncio
import json
import random
import uuid
from datetime import datetime, timedelta

from src.graph.state import CandidateState
from src.utils.logger import get_logger

log = get_logger("graph.nodes")


async def send_request(state: CandidateState) -> dict:
    """索要简历：reset → click → 发话术 → 更新DB

    话术策略：
    - 从 DB 读岗位的 resume_request_intro（一定非空，创建岗位时会用默认模板回填）
    - 若 resume_intro_customized=0（默认模板）→ 发一条消息（就是 intro 本身）
    - 若 resume_intro_customized=1（自定义）→ 拆成三段独立消息发送：
        1. "您好！感谢您对 {position} 岗位的关注，下面是岗位介绍："
        2. 用户自定义的 intro 内容
        3. "若您对该岗位仍有意向，请向我们发送简历，我们将帮您评估~"
      三段之间加短延时，保证 BOSS 界面能稳定接收。
    - 兜底：如果 DB 没查到岗位或 intro 为空，退回原始硬编码默认话术
    """
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    from src.graph.runtime import get_navigator
    import aiomysql
    import asyncio as _asyncio

    nav = get_navigator()
    boss_chat_name = state["boss_chat_name"]
    position_name = state.get("position_name", "")

    if not state.get("skip_navigation"):
        # 1. 刷新列表
        await broadcast_log("info", f"[{boss_chat_name}] 刷新未读列表...")
        await nav.reset_to_unread()

        # 2. 点击候选人
        await broadcast_log("info", f"[{boss_chat_name}] 定位并点击对话...")
        click_result, misclicked = await nav.click_candidate(boss_chat_name)
        if click_result == "defer":
            await broadcast_log("info", f"[{boss_chat_name}] 不在可见范围，稍后重试")
            result = {"defer": True}
            if misclicked:
                result["misclicked_name"] = misclicked
            return result

    # 3. 从 DB 读岗位话术配置
    pool = await get_pool()
    resume_intro = None
    is_customized = False
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT resume_request_intro, resume_intro_customized "
                "FROM jd_positions WHERE title = %s AND is_active = 1",
                (position_name,),
            )
            row = await cur.fetchone()
            if row:
                resume_intro = row.get("resume_request_intro")
                is_customized = bool(row.get("resume_intro_customized"))

    # 4. 发送话术
    if is_customized and resume_intro:
        # 三段式：欢迎语 + 岗位介绍 + 邀请发送简历
        segments = [
            f"您好！感谢您对{position_name}岗位的关注，下面是岗位介绍：",
            resume_intro,
            "若您对该岗位仍有意向，请向我们发送简历（PDF格式），我们将帮您评估~",
        ]
        await broadcast_log("info", f"[{boss_chat_name}] 发送简历请求话术（三段式）...")
        for i, seg in enumerate(segments, 1):
            await nav.send_message(seg)
            log.info("send_request_segment_done", name=boss_chat_name, segment=i)
            if i < len(segments):
                # 段之间稍作停顿，避免 BOSS 输入框状态跟不上
                await _asyncio.sleep(1.0)
    else:
        # 默认话术：DB 已存好完整文本（占位符已替换）；万一为空则回退硬编码模板
        text = resume_intro or (
            f"您好！感谢您对{position_name}岗位的关注，麻烦您发一份简历（pdf格式），我这边帮您评估一下～"
        )
        await broadcast_log("info", f"[{boss_chat_name}] 发送简历请求话术...")
        await nav.send_message(text)

    # 5. 更新候选人状态
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await update_candidate_status(cur, state["candidate_id"], "waiting_for_resume")

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 已发送简历请求，等待回复")
    log.info("send_request_done", name=boss_chat_name, customized=is_customized)
    return {"status": "waiting_for_resume"}


async def check_resume(state: CandidateState) -> dict:
    """检测简历 + 下载：reset → click → 检查同意/PDF → 点同意 → 重载 → 下载"""
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    from src.graph.runtime import get_navigator
    from src.utils.file_watcher import find_resume_pdf, move_pdf_to_dest
    import aiomysql
    import os

    nav = get_navigator()
    boss_chat_name = state["boss_chat_name"]
    candidate_id = state["candidate_id"]

    if not state.get("skip_navigation"):
        # 1. 打开对话
        await broadcast_log("info", f"[{boss_chat_name}] 刷新未读列表...")
        await nav.reset_to_unread()

        await broadcast_log("info", f"[{boss_chat_name}] 定位并点击对话...")
        click_result, misclicked = await nav.click_candidate(boss_chat_name)
        if click_result == "defer":
            await broadcast_log("info", f"[{boss_chat_name}] 不在可见范围，稍后重试")
            result = {"defer": True}
            if misclicked:
                result["misclicked_name"] = misclicked
            return result

    # 2. 截图检测对话状态
    await broadcast_log("info", f"[{boss_chat_name}] 检测简历接收状态...")
    cap = nav._capture
    screenshot_path = cap.screenshot_for_coord("detect")
    analyzer = nav._analyzer
    status_result = await analyzer.check_resume_consent(screenshot_path)

    consent_button = status_result.get("consent_button", False)
    has_pdf = status_result.get("has_pdf", False)

    # 情况 c: 都没有
    if not consent_button and not has_pdf:
        await broadcast_log("info", f"[{boss_chat_name}] 未检测到简历或同意卡片，候选人尚未发送")
        return {"status": "waiting_for_resume", "has_resume": False}

    # 情况 a: 有同意按钮 → 点击同意 → 重载 → 再检测
    if consent_button and not has_pdf:
        await broadcast_log("info", f"[{boss_chat_name}] 检测到同意卡片，点击「同意」...")
        clicked = await nav.click_consent_button()
        if not clicked:
            await broadcast_log("warning", f"[{boss_chat_name}] 同意按钮定位失败")
            return {"status": "waiting_for_resume", "has_resume": False}

        # 同意按钮点击后 BOSS 需要一段时间才把简历卡片渲染出来。
        # 旧值 1.5s 在部分场景下不够，导致后续截图看不到 PDF → 走"重载对话"兜底路径
        # 拉长到 5s 让绝大多数场景一次性拿到 PDF，避免多余的 click_candidate_in_all 开销。
        await asyncio.sleep(5.0)

        # 先直接截图检查，大多数情况下同意后 PDF 立即出现
        await broadcast_log("info", f"[{boss_chat_name}] 检测同意后的对话...")
        first_check_path = cap.screenshot("detect")
        first_check_status = await analyzer.check_resume_consent(first_check_path)

        if first_check_status.get("has_pdf"):
            has_pdf = True
            await broadcast_log("info", f"[{boss_chat_name}] ✓ 简历已接收，开始下载")
        else:
            # PDF 未出现，可能是客户端刷新不及时，切换全部列表重载
            await broadcast_log("info", f"[{boss_chat_name}] PDF 未出现，切换到全部列表重载对话...")
            reload_result = await nav.click_candidate_in_all(boss_chat_name)
            if reload_result == "defer":
                await broadcast_log("warning", f"[{boss_chat_name}] 全部列表中未找到，稍后重试")
                return {"defer": True}

            await asyncio.sleep(1.0)
            reload_path = cap.screenshot("detect")
            reload_status = await analyzer.check_resume_consent(reload_path)

            if not reload_status.get("has_pdf"):
                await broadcast_log("info", f"[{boss_chat_name}] 重载后仍未出现简历，下轮重试")
                return {"status": "waiting_for_resume", "has_resume": False}

            has_pdf = True
            await broadcast_log("info", f"[{boss_chat_name}] ✓ 重载后简历已接收，开始下载")

    # --- 下载流程（has_pdf=True 才到这里）---

    # 3. 点击下载图标
    await broadcast_log("info", f"[{boss_chat_name}] 定位 PDF 下载图标...")
    dl_clicked = await nav.click_pdf_download_icon()
    if not dl_clicked:
        await broadcast_log("warning", f"[{boss_chat_name}] 下载图标定位失败，标记为 resume_detected")
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "resume_detected")
        return {"status": "resume_detected", "has_resume": True}

    # 4. 等弹窗 → AppleScript 点击存储
    await asyncio.sleep(1.5)
    await broadcast_log("info", f"[{boss_chat_name}] 确认保存对话框...")
    save_clicked = await nav.confirm_save_dialog()
    if not save_clicked:
        await broadcast_log("warning", f"[{boss_chat_name}] 存储按钮定位失败，标记为 resume_detected")
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "resume_detected")
        return {"status": "resume_detected", "has_resume": True}

    # 5. 在下载目录中查找包含候选人名字的 PDF
    downloads_dir = os.path.expanduser("~/Downloads")
    if not os.path.exists(downloads_dir):
        # Windows 可能在不同路径
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    await broadcast_log("info", f"[{boss_chat_name}] 查找已下载的简历 PDF...")
    pdf_path = await find_resume_pdf(downloads_dir, boss_chat_name, timeout=10)

    if not pdf_path:
        await broadcast_log("warning", f"[{boss_chat_name}] 未找到包含名字的 PDF，标记为 resume_detected")
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "resume_detected")
        return {"status": "resume_detected", "has_resume": True}

    # 6. 移动到 data/resumes/{candidate_id}/
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    dest_dir = os.path.join(base_dir, "data", "resumes", candidate_id)
    final_path = move_pdf_to_dest(pdf_path, dest_dir)

    # 7. 更新 DB
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await update_candidate_status(cur, candidate_id, "resume_downloaded")
            await cur.execute(
                "UPDATE candidates SET resume_path = %s WHERE id = %s",
                (final_path, candidate_id),
            )

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 简历已下载: {os.path.basename(final_path)}")
    log.info("check_resume_downloaded", name=boss_chat_name, path=final_path)
    return {"status": "resume_downloaded", "has_resume": True, "resume_path": final_path}


async def download_resume(state: CandidateState) -> dict:
    """下载简历"""
    log.info("node_placeholder", node="download_resume")
    return {"status": "resume_downloaded"}


async def parse_and_score(state: CandidateState) -> dict:
    """解析简历 + 逐条对照 JD 打分 + 生成评估报告"""
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    from src.llm.client import LLMClient
    from src.resume.parser import extract_text, parse_resume
    from src.resume.scorer import score_resume, generate_report
    import aiomysql
    import json

    candidate_id = state["candidate_id"]
    boss_chat_name = state["boss_chat_name"]
    position_name = state.get("position_name", "")

    pool = await get_pool()
    llm = LLMClient()

    # 1. 获取 resume_path
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT resume_path FROM candidates WHERE id = %s", (candidate_id,))
            row = await cur.fetchone()

    resume_path = row.get("resume_path") if row else None
    if not resume_path:
        await broadcast_log("warning", f"[{boss_chat_name}] resume_path 为空，无法解析")
        return {"status": "error"}

    # 2. PDF 提取文本
    await broadcast_log("info", f"[{boss_chat_name}] 提取简历文本...")
    loop = asyncio.get_event_loop()
    resume_text = await loop.run_in_executor(None, extract_text, resume_path)
    if not resume_text.strip():
        await broadcast_log("warning", f"[{boss_chat_name}] PDF 文本为空")
        return {"status": "error"}

    # 3. LLM 结构化解析
    await broadcast_log("info", f"[{boss_chat_name}] LLM 结构化解析简历...")
    resume_data = await loop.run_in_executor(None, parse_resume, resume_text, llm)

    # 4. 查询 JD
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM jd_positions WHERE id = %s OR title = %s", (position_name, position_name))
            jd_row = await cur.fetchone()

    if not jd_row:
        await broadcast_log("warning", f"[{boss_chat_name}] 未找到岗位 JD: {position_name}")
        return {"status": "error"}

    # required_skills/preferred_skills 可能是 JSON 字符串
    jd = dict(jd_row)
    if isinstance(jd.get("required_skills"), str):
        jd["required_skills"] = json.loads(jd["required_skills"])
    if isinstance(jd.get("preferred_skills"), str):
        jd["preferred_skills"] = json.loads(jd["preferred_skills"])

    # 5. LLM 逐条打分
    await broadcast_log("info", f"[{boss_chat_name}] LLM 逐条匹配打分...")
    score_result = await loop.run_in_executor(None, score_resume, resume_data, jd, llm)

    total_score = score_result.get("total_score", 0)
    recommendation = score_result.get("recommendation", "D")

    # 6. 生成 Markdown 报告
    await broadcast_log("info", f"[{boss_chat_name}] 生成评估报告...")
    report_path = await loop.run_in_executor(
        None, generate_report, score_result, resume_data, position_name, candidate_id
    )

    # 7. 更新 DB
    phone = resume_data.get("phone")
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await update_candidate_status(cur, candidate_id, "parsed_and_scored")
            await cur.execute(
                "UPDATE candidates SET resume_data = %s, match_score = %s, "
                "recommendation = %s, match_report_path = %s, phone = %s WHERE id = %s",
                (json.dumps(resume_data, ensure_ascii=False), total_score,
                 recommendation, report_path, phone, candidate_id),
            )

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 评分完成: {total_score}分, {recommendation}")
    log.info("parse_and_score_done", name=boss_chat_name, score=total_score, rec=recommendation)
    return {
        "status": "parsed_and_scored",
        "match_score": total_score,
        "recommendation": recommendation,
        "auto_reject_low_score": bool(jd.get("auto_reject_low_score", 1)),
        "auto_schedule_interview": bool(jd.get("auto_schedule_interview", 0)),
    }


async def wait_approval(state: CandidateState) -> dict:
    """标记待审批，图结束"""
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    import aiomysql

    candidate_id = state["candidate_id"]
    boss_chat_name = state["boss_chat_name"]

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await update_candidate_status(cur, candidate_id, "pending_approval")

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 已标记待审批，等待 HR 决策")
    log.info("wait_approval_done", name=boss_chat_name)
    return {"status": "pending_approval"}


async def send_interview_invite(state: CandidateState) -> dict:
    """发送面试邀请"""
    log.info("node_placeholder", node="send_interview_invite")
    return {"status": "interview_scheduled"}


async def send_rejection(state: CandidateState) -> dict:
    """发送拒绝消息"""
    log.info("node_placeholder", node="send_rejection")
    return {"status": "rejected"}


async def click_not_suitable(state: CandidateState) -> dict:
    """评分 C/D，点击对话右上角「不合适」按钮，状态 → rejected"""
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    from src.graph.runtime import get_navigator
    import aiomysql

    nav = get_navigator()
    boss_chat_name = state["boss_chat_name"]
    candidate_id = state["candidate_id"]

    await broadcast_log("info", f"[{boss_chat_name}] 评分较低，点击「不合适」...")
    await nav.click_not_suitable_button()

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await update_candidate_status(cur, candidate_id, "rejected")

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 已标记为不合适")
    log.info("click_not_suitable_done", name=boss_chat_name)
    return {"status": "rejected"}


# ============================================================
# 自动约面
# ============================================================


MAX_CANDIDATES_PER_SLOT = 2  # 每个 1 小时时段最多容纳的候选人数（BOSS 面试可并行/连排）


def _compute_available_slots(schedule_rules, occupied_rows, start_date, end_date,
                             max_per_slot: int = MAX_CANDIDATES_PER_SLOT):
    """
    从岗位固定面试排班(interview_schedule)展开具体日期，按 1 小时切分。
    每个 1 小时时段最多容纳 max_per_slot 位候选人（默认 2）；
    只有当已占人数达到上限时才排除该时段。

    schedule_rules: [{"day_of_week": 7, "start_time": "14:00", "end_time": "17:00"}, ...]
        day_of_week: 1=周一 ... 7=周日；假定时间对齐到整点
    occupied_rows: DB 查出的已占用 interview_slots（每条记录 = 1 位已约候选人）
    start_date, end_date: 展开范围
    """
    # 按 (date, start, end) 计数已占人数
    occupied_count: dict[tuple[str, str, str], int] = {}
    for row in occupied_rows:
        d = str(row["date"]) if not isinstance(row["date"], str) else row["date"]
        s = str(row["start_time"])[:5]
        e = str(row["end_time"])[:5]
        key = (d, s, e)
        occupied_count[key] = occupied_count.get(key, 0) + 1

    available = []
    current = start_date
    while current <= end_date:
        iso_weekday = current.isoweekday()
        for rule in schedule_rules:
            if rule["day_of_week"] == iso_weekday:
                d_str = current.isoformat()
                start_h, start_m = map(int, rule["start_time"][:5].split(":"))
                end_h, end_m = map(int, rule["end_time"][:5].split(":"))
                slot_start = start_h * 60 + start_m
                slot_end = end_h * 60 + end_m
                while slot_start + 60 <= slot_end:
                    s = f"{slot_start // 60:02d}:{slot_start % 60:02d}"
                    e = f"{(slot_start + 60) // 60:02d}:{(slot_start + 60) % 60:02d}"
                    if occupied_count.get((d_str, s, e), 0) < max_per_slot:
                        available.append({"date": d_str, "start_time": s, "end_time": e})
                    slot_start += 60
        current += timedelta(days=1)

    # 排序保证"时间最近优先"（防御排班规则乱序导致 _format_time_slots 截断错时段）
    available.sort(key=lambda s: (s["date"], s["start_time"]))
    return available


def _format_time_slots(slots, limit: int = 4):
    """将可用时段格式化为编号列表文本；默认只取最近的 limit 条（slots 已按时间升序）。"""
    weekday_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
    limited = slots[:limit] if limit else slots
    lines = []
    for i, slot in enumerate(limited, 1):
        d = datetime.strptime(slot["date"], "%Y-%m-%d")
        wd = weekday_map[d.weekday()]
        lines.append(f"{i}. {slot['date']} {wd} {slot['start_time']}-{slot['end_time']}")
    return "\n".join(lines)


async def send_schedule_options(state: CandidateState) -> dict:
    """评分 A/B + auto_schedule_interview，自动发送面试时间选项"""
    from src.api.ws import broadcast_log
    from src.db.crud import update_candidate_status
    from src.db.database import get_pool
    from src.graph.runtime import get_navigator
    from src.llm.prompts import SCHEDULE_OPTIONS_TEMPLATE
    from src.utils.config_loader import load_config
    import aiomysql

    nav = get_navigator()
    config = load_config()
    boss_chat_name = state["boss_chat_name"]
    candidate_id = state["candidate_id"]
    position_name = state.get("position_name", "")

    pool = await get_pool()

    # 1. 查岗位信息，获取 hr_name
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT * FROM jd_positions WHERE title = %s AND is_active = 1",
                (position_name,),
            )
            jd = await cur.fetchone()

    if not jd:
        await broadcast_log("warning", f"[{boss_chat_name}] 未找到岗位: {position_name}，转人工")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "pending_approval")
        return {"status": "pending_approval"}

    hr_name = jd.get("hr_name")
    if not hr_name:
        await broadcast_log("warning", f"[{boss_chat_name}] 岗位未配置负责 HR，转人工")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "pending_approval")
        return {"status": "pending_approval"}

    # 2. 找到面试官
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id FROM interviewers WHERE name = %s AND is_active = 1",
                (hr_name,),
            )
            interviewer = await cur.fetchone()

    if not interviewer:
        await broadcast_log("warning", f"[{boss_chat_name}] 面试官 {hr_name} 不存在，转人工")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "pending_approval")
        return {"status": "pending_approval"}

    interviewer_id = interviewer["id"]

    # 3. 基于岗位固定面试排班，展开未来2周可用时段
    today = datetime.now().date()
    end_date = today + timedelta(days=13)

    schedule_rules = jd.get("interview_schedule")
    if isinstance(schedule_rules, str):
        schedule_rules = json.loads(schedule_rules)
    if not schedule_rules:
        await broadcast_log("warning", f"[{boss_chat_name}] 岗位未配置面试排班，转人工")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "pending_approval")
        return {"status": "pending_approval"}

    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT date, start_time, end_time FROM interview_slots "
                "WHERE interviewer_id = %s AND date >= %s AND date <= %s AND status = 'scheduled'",
                (interviewer_id, today.isoformat(), end_date.isoformat()),
            )
            occupied = await cur.fetchall()

    available_slots = _compute_available_slots(schedule_rules, occupied, today, end_date)

    if not available_slots:
        await broadcast_log("warning", f"[{boss_chat_name}] 无可用面试时段，转人工")
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await update_candidate_status(cur, candidate_id, "pending_approval")
        from src.notify import notify_event
        await notify_event("warning_no_available_slot", {
            "candidate": boss_chat_name,
            "position": position_name,
            "interviewer": interviewer.get("name") if isinstance(interviewer, dict) else "未指定",
            "range_start": today.isoformat(),
            "range_end": end_date.isoformat(),
        })
        return {"status": "pending_approval"}

    # 4. 格式化消息并发送
    time_slots_text = _format_time_slots(available_slots)
    message = SCHEDULE_OPTIONS_TEMPLATE.format(
        position_name=position_name, time_slots=time_slots_text
    )

    await broadcast_log("info", f"[{boss_chat_name}] 发送面试时间选项（{len(available_slots)} 个时段）...")
    await nav.send_message(message)

    # 5. 初始化 dialog history 并更新 DB
    # dialog_history 中只存消息末尾短句作为锚点（避免长消息截断导致 overlap 匹配失败）
    # 完整消息保存在 schedule_message 字段，供 LLM 决策时使用
    now_str = datetime.now().isoformat(timespec="seconds")
    anchor_text = "请回复您方便的时间序号或具体时间，谢谢！"
    dialog_history = [{"role": "agent", "content": anchor_text, "round": 1, "ts": now_str}]

    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "UPDATE candidates SET status = %s, schedule_message = %s, "
                "schedule_dialog_history = %s, schedule_last_sent_at = NOW(), "
                "updated_at = NOW() WHERE id = %s",
                ("scheduling_interview", message,
                 json.dumps(dialog_history, ensure_ascii=False), candidate_id),
            )

    await broadcast_log("info", f"[{boss_chat_name}] ✓ 已发送面试时间，进入短等检测...")

    # 6. 短等：轮询检测回复（已禁用，几乎不会有人在短等时间内回复）
    # pacing = config.pacing
    # poll_rounds = getattr(pacing, "schedule_poll_rounds", 4)
    # poll_min = getattr(pacing, "schedule_poll_interval_min", 30)
    # poll_max = getattr(pacing, "schedule_poll_interval_max", 45)
    #
    # for poll_i in range(poll_rounds):
    #     wait = random.uniform(poll_min, poll_max)
    #     await asyncio.sleep(wait)
    #
    #     import src.api.agent as _agent_mod
    #     _agent_mod._last_heartbeat = datetime.now()
    #
    #     reply_result = await _process_schedule_reply(
    #         candidate_id, boss_chat_name, position_name, interviewer_id, pool, nav, config,
    #         skip_scroll=True
    #     )
    #     if reply_result != "no_reply":
    #         return {"status": reply_result}

    # 短等已禁用；候选人有回复时靠下一轮扫描到未读触发处理
    log.info("send_schedule_options_done", name=boss_chat_name)
    await broadcast_log("info", f"[{boss_chat_name}] 已发送面试时间，等待后续未读触发")
    return {"status": "scheduling_interview"}


async def _check_interview_accepted(nav) -> bool:
    """截图检查对话中是否出现'接受了面试邀请'"""
    cap = nav._capture
    analyzer = nav._analyzer
    screenshot_path = cap.screenshot("detect")
    messages = await analyzer.extract_chat_messages(screenshot_path)
    for msg in messages:
        if "接受了面试邀请" in msg.get("content", ""):
            return True
    return False


async def _poll_interview_accepted(nav, boss_chat_name, rounds=3, interval_min=30, interval_max=60) -> bool:
    """短等轮询检测候选人是否接受面试邀请"""
    from src.api.ws import broadcast_log
    for i in range(rounds):
        wait = random.uniform(interval_min, interval_max)
        await broadcast_log("info", f"[{boss_chat_name}] 等待候选人接受面试邀请... ({i+1}/{rounds}, {int(wait)}s)")
        await asyncio.sleep(wait)

        import src.api.agent as _agent_mod
        _agent_mod._last_heartbeat = datetime.now()

        if await _check_interview_accepted(nav):
            return True
    return False


async def _process_schedule_reply(
    candidate_id, boss_chat_name, position_name, interviewer_id, pool, nav, config,
    skip_scroll=False
):
    """
    消息提取 + 决策流程（层1/层2 共用）。
    返回最终状态字符串: "interview_scheduled" / "pending_approval" / "scheduling_interview" / "no_reply"
    """
    from src.api.ws import broadcast_log
    from src.llm.client import LLMClient
    from src.llm.prompts import CHECK_SCHEDULE_DECISION_PROMPT
    from src.utils.exceptions import InterviewCardFailure, RiskControlDetected
    import aiomysql

    llm = LLMClient()
    cap = nav._capture
    analyzer = nav._analyzer

    # 截图对话区域提取消息
    screenshot_path = cap.screenshot("detect")
    messages = await analyzer.extract_chat_messages(screenshot_path)

    if not messages:
        return "no_reply"

    # 检测对话历史里是否有"面试已取消 / 重新邀约"标记
    # 有则需要在 send_interview_card 里做 Step 1.5 的重新邀约检查，否则跳过省一次 LLM 调用
    _CANCELLED_MARKERS = ("面试已取消", "邀请已取消", "重新邀约")
    has_cancelled_interview = any(
        any(marker in m.get("content", "") for marker in _CANCELLED_MARKERS)
        for m in messages
    )

    # 从 DB 读取当前 dialog history 和 schedule_message
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT schedule_message, schedule_dialog_history FROM candidates WHERE id = %s",
                (candidate_id,),
            )
            row = await cur.fetchone()

    schedule_message = row.get("schedule_message", "") if row else ""
    existing_history = row.get("schedule_dialog_history") if row else None
    if isinstance(existing_history, str):
        existing_history = json.loads(existing_history)
    if not existing_history:
        existing_history = []

    # 锚点过滤：判断可见消息是否与 dialog_history 有交集
    # 长消息可能只有中间部分可见（顶部被滚出屏幕），所以除了前缀匹配外，
    # 还检查可见消息内容是否是 DB 中某条消息的子串，或反之
    existing_contents = {m.get("content", "")[:50] for m in existing_history}
    existing_full_texts = [m.get("content", "") for m in existing_history]
    has_overlap = False
    for msg in messages:
        content = msg.get("content", "")
        if content[:50] in existing_contents:
            has_overlap = True
            break
        if len(content) > 10:
            for full in existing_full_texts:
                if content in full or content[:30] in full or full in content:
                    has_overlap = True
                    break
        if has_overlap:
            break

    if not has_overlap and schedule_message and existing_history and not skip_scroll:
        # 可见消息与已有历史完全无交集，尝试翻页找锚点
        cap.scroll_chat_dialog("up", amount=8)
        await asyncio.sleep(0.8)
        screenshot_path2 = cap.screenshot("detect")
        messages_up = await analyzer.extract_chat_messages(screenshot_path2)
        # 拼接：翻页内容 + 当前可见内容
        messages = messages_up + messages
        # 翻回底部，确保后续操作（发消息等）在正确位置
        cap.scroll_chat_dialog("down", amount=15)
        await asyncio.sleep(0.5)
    now_str = datetime.now().isoformat(timespec="seconds")
    current_round = max((m.get("round", 1) for m in existing_history), default=1)

    # 锚点过滤：找到锚点消息位置，丢弃之前的所有消息
    # 锚点 = history 中首条 agent 消息的内容（短句："请回复您方便的时间序号或具体时间，谢谢！"）
    anchor_text = existing_history[0]["content"] if existing_history else ""
    anchor_idx = -1
    for i, msg in enumerate(messages):
        content = msg.get("content", "")
        if anchor_text and anchor_text in content:
            anchor_idx = i
            break
    if anchor_idx >= 0:
        messages = messages[anchor_idx:]

    # 去重追加新消息，同时排除属于 schedule_message 的片段
    new_messages = []
    for msg in messages:
        content = msg.get("content", "")
        # 跳过已在历史中的内容
        if content[:50] in existing_contents:
            continue
        # 跳过属于 schedule_message 一部分的 agent 消息（LLM 可能截断提取）
        if msg["role"] == "agent" and schedule_message and content in schedule_message:
            continue
        # 跳过 schedule_message 中包含该提取内容的情况（反向子串）
        if msg["role"] == "agent" and schedule_message and len(content) > 10:
            if any(line in schedule_message for line in content.split("\n") if len(line) > 5):
                continue
        new_messages.append({
            "role": msg["role"],
            "content": content,
            "round": current_round,
            "ts": now_str,
        })
        existing_contents.add(content[:50])

    if not new_messages:
        # 去重后无新消息，但有未读触发进来 → 候选人可能重发了相同内容
        # 拿 history 里最后一条 candidate 消息重试决策
        last_candidate_msg = None
        for m in reversed(existing_history):
            if m.get("role") == "candidate":
                last_candidate_msg = m
                break
        if last_candidate_msg:
            new_messages = [last_candidate_msg]
        else:
            return "no_reply"

    # 检查是否有候选人回复
    has_candidate_reply = any(m["role"] == "candidate" for m in new_messages)
    if not has_candidate_reply:
        return "no_reply"

    # 更新 dialog history
    updated_history = existing_history + new_messages
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "UPDATE candidates SET schedule_dialog_history = %s, updated_at = NOW() WHERE id = %s",
                (json.dumps(updated_history, ensure_ascii=False), candidate_id),
            )

    # 查询当前可用时段（基于岗位固定排班）
    today = datetime.now().date()
    end_date = today + timedelta(days=14)

    # 获取岗位的 interview_schedule 和 interview_mode
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT interview_schedule, interview_mode FROM jd_positions WHERE title = %s AND is_active = 1",
                (position_name,),
            )
            jd_row = await cur.fetchone()
            schedule_rules = jd_row.get("interview_schedule") if jd_row else None
            if isinstance(schedule_rules, str):
                schedule_rules = json.loads(schedule_rules)
            # 【新增 · 2026-07-20】岗位面试形式，默认线下；未配置岗位或列缺失时也走线下
            desired_interview_mode = (jd_row or {}).get("interview_mode") or "offline"
            if desired_interview_mode not in ("offline", "online"):
                desired_interview_mode = "offline"

            await cur.execute(
                "SELECT date, start_time, end_time FROM interview_slots "
                "WHERE interviewer_id = %s AND date >= %s AND date <= %s AND status = 'scheduled'",
                (interviewer_id, today.isoformat(), end_date.isoformat()),
            )
            occupied = await cur.fetchall()

    available_slots = _compute_available_slots(schedule_rules or [], occupied, today, end_date)
    slots_text = _format_time_slots(available_slots) if available_slots else "（暂无可用时段）"

    # 构建对话历史文本（首条用完整 schedule_message 代替锚点短句，让 LLM 看到完整时间列表）
    dialog_text = ""
    for i, m in enumerate(updated_history):
        role_label = "HR" if m["role"] == "agent" else "候选人"
        content = m["content"]
        if i == 0 and m["role"] == "agent" and schedule_message:
            content = schedule_message
        dialog_text += f"{role_label}: {content}\n"

    # LLM 决策
    decision_prompt = CHECK_SCHEDULE_DECISION_PROMPT.format(
        dialog_history=dialog_text, available_slots=slots_text
    )
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(None, llm.chat, decision_prompt)
    log.info("schedule_decision_raw", response=raw[:200])

    try:
        decision = json.loads(raw.strip().strip("```json").strip("```").strip())
    except (json.JSONDecodeError, ValueError):
        log.warning("schedule_decision_parse_failed", raw=raw[:200])
        return "no_reply"

    status = decision.get("status", "no_reply")
    await broadcast_log("info", f"[{boss_chat_name}] 约面决策: {status}")

    if status == "confirmed":
        # 尝试锁定时间
        confirmed_date = decision.get("date", "")
        confirmed_start = decision.get("start_time", "")
        confirmed_end = decision.get("end_time", "")

        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                # 检查该时段是否已达容量上限（每 1h 时段最多 MAX_CANDIDATES_PER_SLOT 人）
                await cur.execute(
                    "SELECT COUNT(*) AS cnt FROM interview_slots "
                    "WHERE interviewer_id = %s AND date = %s AND start_time = %s AND status = 'scheduled'",
                    (interviewer_id, confirmed_date, confirmed_start),
                )
                row_cnt = await cur.fetchone()
                current_count = row_cnt["cnt"] if row_cnt else 0
                conflict = current_count >= MAX_CANDIDATES_PER_SLOT

                if conflict:
                    # 已被占：回复候选人 + 发送剩余时间
                    remaining = [s for s in available_slots
                                 if not (s["date"] == confirmed_date and s["start_time"] == confirmed_start)]
                    if remaining:
                        slots_msg = _format_time_slots(remaining)
                        reply = f"抱歉，{confirmed_date} {confirmed_start} 已被预约。以下是剩余可选时间：\n{slots_msg}\n请选择其他时间，谢谢！"
                    else:
                        reply = "抱歉，该时间已被预约，目前暂无其他可选时间。我们稍后会再与您联系。"
                    await nav.send_message(reply)
                    now_str2 = datetime.now().isoformat(timespec="seconds")
                    updated_history.append({"role": "agent", "content": reply, "round": current_round, "ts": now_str2})
                    await cur.execute(
                        "UPDATE candidates SET schedule_dialog_history = %s, "
                        "schedule_last_sent_at = NOW(), updated_at = NOW() WHERE id = %s",
                        (json.dumps(updated_history, ensure_ascii=False), candidate_id),
                    )
                    await broadcast_log("info", f"[{boss_chat_name}] 时间冲突，已发送剩余可选时间")
                    return "scheduling_interview"

        # ── 候选人确认时间，按面试形式分流 ──────────────────────────────────
        # 线上：直接钉钉通知 HR → pending_approval（不发卡片、不发话术）
        # 线下：发卡片 → 锁时段 → interview_card_sent → 下轮扫描处理候选人接受
        from src.notify import notify_event

        interviewer_name = "未指定"
        try:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "SELECT name FROM interviewers WHERE id = %s",
                        (interviewer_id,),
                    )
                    row = await cur.fetchone()
                    if row and row.get("name"):
                        interviewer_name = row["name"]
        except Exception:
            pass

        if desired_interview_mode == "online":
            # ── 线上：直接转人工 ──
            await notify_event("warning_candidate_confirmed_manual", {
                "candidate": boss_chat_name,
                "position": position_name,
                "interviewer": interviewer_name,
                "slot": (confirmed_date, confirmed_start, confirmed_end),
            })
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                        (candidate_id,),
                    )
            await broadcast_log(
                "info",
                f"[{boss_chat_name}] 线上面试 · 候选人确认时间 {confirmed_date} "
                f"{confirmed_start}-{confirmed_end}，已通知钉钉转人工",
            )
            return "pending_approval"

        # ── 线下：发卡片 → 锁时段 → interview_card_sent → 处理下一个 ──
        try:
            await nav.send_interview_card(
                confirmed_date, confirmed_start, confirmed_end,
                check_reinvite_card=has_cancelled_interview,
                desired_mode="offline",
            )
            await broadcast_log("info", f"[{boss_chat_name}] 线下面试 · 面试卡片已发送")
        except RiskControlDetected:
            raise
        except Exception as e:
            log.warning("send_interview_card_failed", error=str(e), candidate=boss_chat_name)
            await broadcast_log("warning", f"[{boss_chat_name}] 面试卡片发送失败，触发熔断: {e}")
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                        (candidate_id,),
                    )
            raise InterviewCardFailure(
                candidate_name=boss_chat_name,
                position=position_name,
                slot=(confirmed_date, confirmed_start, confirmed_end),
                reason=str(e),
            ) from e

        # 锁定时段 + 状态置 interview_card_sent（等候选人接受后会出现未读，下一轮扫描时处理）
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                slot_id = str(uuid.uuid4())
                await cur.execute(
                    "INSERT INTO interview_slots (id, candidate_id, interviewer_id, date, start_time, end_time, status) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'scheduled')",
                    (slot_id, candidate_id, interviewer_id, confirmed_date, confirmed_start, confirmed_end),
                )
                await cur.execute(
                    "UPDATE candidates SET status = 'interview_card_sent', updated_at = NOW() WHERE id = %s",
                    (candidate_id,),
                )
        await broadcast_log(
            "info",
            f"[{boss_chat_name}] 线下面试 · 已锁定 {confirmed_date} {confirmed_start}-{confirmed_end}，"
            f"等待候选人接受（下轮扫描处理）",
        )
        return "interview_card_sent"

    elif status == "rejected":
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                    (candidate_id,),
                )
        await broadcast_log("info", f"[{boss_chat_name}] 候选人拒绝所有时间，转人工")
        return "pending_approval"

    elif status == "counter_proposal":
        # 检查累计回复轮次
        agent_replies = sum(1 for m in updated_history if m["role"] == "agent")
        if agent_replies >= 3:
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                        (candidate_id,),
                    )
            await broadcast_log("info", f"[{boss_chat_name}] 多轮未敲定，转人工")
            return "pending_approval"

        # 回复一次：只能选这些时间
        if available_slots:
            slots_msg = _format_time_slots(available_slots)
            reply = f"感谢回复！目前我们可选的面试时间如下：\n{slots_msg}\n请问其中有您方便的时间吗？"
        else:
            reply = "感谢回复！目前暂无其他可选时间，我们稍后会再与您联系。"
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                        (candidate_id,),
                    )
            return "pending_approval"

        await nav.send_message(reply)
        now_str3 = datetime.now().isoformat(timespec="seconds")
        updated_history.append({"role": "agent", "content": reply, "round": current_round + 1, "ts": now_str3})
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET schedule_dialog_history = %s, "
                    "schedule_last_sent_at = NOW(), updated_at = NOW() WHERE id = %s",
                    (json.dumps(updated_history, ensure_ascii=False), candidate_id),
                )
        await broadcast_log("info", f"[{boss_chat_name}] 候选人追问，已回复可选时间")
        return "scheduling_interview"

    elif status == "inquiry":
        from src.llm.prompts import SCHEDULE_INQUIRY_REPLY
        if available_slots:
            slots_msg = _format_time_slots(available_slots)
            reply = SCHEDULE_INQUIRY_REPLY.format(time_slots=slots_msg)
        else:
            reply = "感谢您的关注！关于您提到的问题，面试时会为您做详细的介绍和解答。我们稍后会再与您联系，谢谢！"
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                        (candidate_id,),
                    )
            return "pending_approval"

        await nav.send_message(reply)
        now_str4 = datetime.now().isoformat(timespec="seconds")
        updated_history.append({"role": "agent", "content": reply, "round": current_round + 1, "ts": now_str4})
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "UPDATE candidates SET schedule_dialog_history = %s, "
                    "schedule_last_sent_at = NOW(), updated_at = NOW() WHERE id = %s",
                    (json.dumps(updated_history, ensure_ascii=False), candidate_id),
                )
        await broadcast_log("info", f"[{boss_chat_name}] 候选人咨询非面试问题，已引导回时间确认")
        return "scheduling_interview"

    return "no_reply"


async def check_schedule_reply(candidate, navigator, pool):
    """
    独立函数（非图节点），供 agent.py 的层2/层3 调用。
    从全部列表打开候选人对话，执行消息提取+决策。
    返回处理后的状态字符串。
    """
    from src.api.ws import broadcast_log
    from src.utils.config_loader import load_config

    config = load_config()
    boss_chat_name = candidate["boss_chat_name"]
    candidate_id = candidate["id"]
    position_name = candidate.get("position_name", "")

    # 找到面试官 ID
    import aiomysql
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT hr_name FROM jd_positions WHERE title = %s AND is_active = 1",
                (position_name,),
            )
            jd = await cur.fetchone()

    if not jd or not jd.get("hr_name"):
        return "scheduling_interview"

    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id FROM interviewers WHERE name = %s AND is_active = 1",
                (jd["hr_name"],),
            )
            interviewer = await cur.fetchone()

    if not interviewer:
        return "scheduling_interview"

    interviewer_id = interviewer["id"]

    result = await _process_schedule_reply(
        candidate_id, boss_chat_name, position_name, interviewer_id, pool, navigator, config
    )

    # 如果有回复且处理后仍为 scheduling_interview，执行短等（已禁用）
    # if result == "scheduling_interview":
    #     pacing = config.pacing
    #     poll_rounds = getattr(pacing, "schedule_poll_rounds", 4)
    #     poll_min = getattr(pacing, "schedule_poll_interval_min", 30)
    #     poll_max = getattr(pacing, "schedule_poll_interval_max", 45)
    #
    #     for _ in range(poll_rounds):
    #         wait = random.uniform(poll_min, poll_max)
    #         await asyncio.sleep(wait)
    #
    #         import src.api.agent as _agent_mod
    #         _agent_mod._last_heartbeat = datetime.now()
    #
    #         r = await _process_schedule_reply(
    #             candidate_id, boss_chat_name, position_name, interviewer_id, pool, navigator, config
    #         )
    #         if r != "no_reply":
    #             result = r
    #             break

    return result
