import asyncio
import random
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter

from src.utils.config_loader import load_config
from src.utils.exceptions import InterviewCardFailure, RiskControlDetected
from src.utils.interrupt import save_interrupt_record, load_interrupt_record, clear_interrupt_record
from src.utils.logger import get_logger

log = get_logger("api.agent")
router = APIRouter(prefix="/api/agent", tags=["agent"])

_agent_task: asyncio.Task | None = None
_agent_running: bool = False
_next_check: datetime | None = None
_current_context: dict | None = None
_last_heartbeat: datetime | None = None
_watchdog_task: asyncio.Task | None = None
_force_stopped: bool = False

MAX_DEFER_PER_CANDIDATE = 3
CANDIDATE_PROCESSING_TIMEOUT = 600  # 单个候选人最多处理 10 分钟
HEARTBEAT_STALE_SECONDS = 600  # 超过 10 分钟无心跳视为可能卡住


def split_scan_name(name: str) -> tuple[str, str]:
    """'韦芙蓉_数据标注' → ('韦芙蓉', '数据标注')"""
    parts = name.rsplit("_", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return name, ""


async def _recover_from_interrupt(record: dict, navigator, graph, pool):
    """从中断记录恢复：处理被中断的候选人"""
    import aiomysql
    from src.api.ws import broadcast_log
    from src.db.crud import get_or_create_candidate
    from src.db.models import CandidateStatus

    reason = record.get("reason", "unknown")
    await broadcast_log("info", f"检测到上次中断记录（原因: {reason}），开始恢复处理...")

    to_recover = []

    # 当前正在处理的候选人
    current = record.get("current_candidate")
    if current and current.get("boss_chat_name"):
        to_recover.append(current["boss_chat_name"])

    # 误点的候选人
    misclicked = record.get("misclicked_candidates") or []
    for mc in misclicked:
        if mc not in to_recover:
            to_recover.append(mc)

    if not to_recover:
        await broadcast_log("info", "中断记录中无需恢复的候选人")
        return

    navigator._capture.activate_window()
    await asyncio.sleep(0.5)

    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            for name in to_recover:
                boss_chat_name, position_name = split_scan_name(name)
                if not position_name:
                    boss_chat_name = name
                    position_name = ""

                # 岗位校验
                from src.db.crud import is_position_active
                if not await is_position_active(cur, position_name):
                    await broadcast_log("info", f"恢复跳过 {boss_chat_name}（岗位「{position_name or '未识别'}」未在系统中配置）")
                    continue

                candidate = await get_or_create_candidate(cur, boss_chat_name, position_name)

                if candidate["status"] in {s.value for s in CandidateStatus.terminal_statuses()}:
                    await broadcast_log("info", f"恢复跳过 {boss_chat_name}（终态: {candidate['status']}）")
                    continue

                if candidate["status"] == CandidateStatus.PENDING_APPROVAL.value:
                    await broadcast_log("info", f"恢复跳过 {boss_chat_name}（等待审批）")
                    continue

                await broadcast_log("info", f"恢复处理: {boss_chat_name}（从全部列表定位）")
                click_result = await navigator.click_candidate_in_all(boss_chat_name)
                if click_result != "ok":
                    await broadcast_log("warning", f"恢复处理: {boss_chat_name} 在全部列表中未找到，跳过")
                    continue

                initial_state = {
                    "candidate_id": candidate["id"],
                    "boss_chat_name": boss_chat_name,
                    "position_name": position_name,
                    "status": candidate["status"],
                }

                try:
                    result = await asyncio.wait_for(
                        graph.ainvoke(initial_state),
                        timeout=CANDIDATE_PROCESSING_TIMEOUT,
                    )
                    await broadcast_log("info", f"恢复完成: {boss_chat_name} → {result.get('status', '?')}")
                except asyncio.TimeoutError:
                    await broadcast_log("error", f"恢复处理 {boss_chat_name} 超时，跳过")
                except RiskControlDetected:
                    raise
                except Exception as e:
                    await broadcast_log("error", f"恢复处理 {boss_chat_name} 异常: {e}")

    await broadcast_log("info", "中断恢复完成")


async def _start_and_scan():
    global _agent_running, _next_check, _current_context, _last_heartbeat
    import aiomysql

    from src.api.ws import broadcast_log
    from src.db.crud import get_or_create_candidate
    from src.db.database import get_pool
    from src.db.models import CandidateStatus
    from src.graph.builder import build_graph
    from src.interaction.keyboard import HumanKeyboard
    from src.interaction.mouse import HumanMouse
    from src.interaction.navigator import BossNavigator
    from src.llm.client import LLMClient
    from src.perception.analyzer import ScreenAnalyzer
    from src.perception.capture import DesktopCapture
    from src.perception.scanner import UnreadScanner

    _agent_running = True
    _current_context = None
    load_dotenv()

    await broadcast_log("info", "正在检测 BOSS 直聘窗口...")
    cap = DesktopCapture()
    window = cap.find_window()

    if not window:
        await broadcast_log("error", "未检测到 BOSS 直聘窗口，请确认客户端已打开")
        from src.notify import notify_event
        await notify_event("warning_boss_window_missing", {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        _agent_running = False
        return

    await broadcast_log("info", f"已检测到 BOSS 窗口 (ID: {window.get('id') or window.get('hwnd')}, 尺寸: {int(window['width'])}x{int(window['height'])})")

    llm = LLMClient()
    analyzer = ScreenAnalyzer(llm)
    mouse = HumanMouse()
    keyboard = HumanKeyboard()
    navigator = BossNavigator(cap, analyzer, mouse, keyboard)
    scanner = UnreadScanner(cap, analyzer, navigator)

    from src.graph.runtime import init_runtime, register_heartbeat_updater
    init_runtime(navigator)

    # 注册心跳更新回调，供 navigator/nodes 在长耗时操作中主动 push_heartbeat
    def _update_heartbeat():
        global _last_heartbeat
        _last_heartbeat = datetime.now()
    register_heartbeat_updater(_update_heartbeat)

    graph = build_graph()

    config = load_config()
    interval = config.agent.polling_interval_seconds
    pool = await get_pool()

    # --- 启动时检查中断记录 ---
    record = load_interrupt_record()
    if record:
        try:
            await _recover_from_interrupt(record, navigator, graph, pool)
        except RiskControlDetected:
            await broadcast_log("error", "⚠️ 恢复过程中再次触发风控验证，Agent 已暂停。请手动完成验证后重启。")
            from src.notify import notify_event
            await notify_event("risk_control", {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "screenshot_path": "",
            })
            _agent_running = False
            return
        except Exception as e:
            await broadcast_log("error", f"中断恢复异常: {e}")
        finally:
            clear_interrupt_record()

    async def _run_one_round():
        global _current_context, _last_heartbeat
        # 清理上一轮截图
        import shutil
        screenshots_dir = Path("data/screenshots/detect")
        if screenshots_dir.exists():
            shutil.rmtree(screenshots_dir)
            screenshots_dir.mkdir(parents=True, exist_ok=True)

        # 记住本轮开始前用户所在的前台应用（用于结束后切回）
        from src.utils.window import get_foreground_app
        user_app = get_foreground_app()

        try:
            await _scan_and_process(user_app)
        finally:
            _current_context = None
            await broadcast_log("info", "本轮处理完毕")
            if user_app and user_app != cap._app_name:
                from src.utils.window import activate_app
                activate_app(user_app)
                await broadcast_log("info", f"已切回 {user_app}")

    async def _scan_and_process(user_app):
        global _current_context, _last_heartbeat

        await broadcast_log("info", "开始未读消息扫描...")
        result = await scanner.scan_all()
        _last_heartbeat = datetime.now()
        await broadcast_log("info", f"扫描完成: 共 {result.total_pages} 页, {result.total_candidates} 位未读候选人")

        if not result.merged_candidates:
            await broadcast_log("info", "当前无未读消息")

        for name in (result.merged_candidates or []):
            await broadcast_log("info", f"  · {name}")

        # 阶段1: 处理未读候选人
        misclicked = await _process_candidates(result.merged_candidates or [])

        # 阶段2: 补偿误点候选人
        await _compensate_misclicked(misclicked)

        # 阶段3: 超时催促
        await _remind_timeout_candidates()

        # 阶段4: 推荐打招呼
        await _greet_recommended()

    async def _process_candidates(candidate_names: list[str]) -> list[str]:
        """处理未读候选人列表，返回误点候选人列表"""
        global _current_context, _last_heartbeat, _agent_running

        pending = list(candidate_names)
        defer_count: dict[str, int] = {}
        misclicked: list[str] = []
        processed_count = 0
        pacing = config.pacing

        while pending:
            name = pending.pop(0)
            boss_chat_name, position_name = split_scan_name(name)

            # 每次循环单独获取 cursor，避免长时间占用连接导致超时
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    # 岗位校验：未配置的岗位不处理、不入库
                    from src.db.crud import is_position_active
                    if not await is_position_active(cur, position_name):
                        await broadcast_log("info", f"跳过 {boss_chat_name}（岗位「{position_name or '未识别'}」未在系统中配置）")
                        continue

                    # 查/建 DB
                    candidate = await get_or_create_candidate(cur, boss_chat_name, position_name)

            # 终态跳过
            if candidate["status"] in {s.value for s in CandidateStatus.terminal_statuses()}:
                await broadcast_log("info", f"跳过 {boss_chat_name}（终态: {candidate['status']}）")
                continue

            # pending_approval 跳过
            if candidate["status"] == CandidateStatus.PENDING_APPROVAL.value:
                await broadcast_log("info", f"跳过 {boss_chat_name}（等待审批）")
                continue

            # scheduling_interview 特殊处理：不走图，直接从未读列表点击检测回复
            if candidate["status"] == "scheduling_interview":
                await broadcast_log("info", f"[{boss_chat_name}] 检测到未读，检查约面回复...")
                try:
                    navigator._capture.activate_window()
                    await asyncio.sleep(0.5)
                    await navigator.reset_to_unread()
                    click_result, _ = await navigator.click_candidate(boss_chat_name)
                    if click_result == "ok":
                        from src.graph.nodes import check_schedule_reply
                        # 加超时包装（选项 A）：避免 send_interview_card 内部慢速循环卡死主循环
                        reply_status = await asyncio.wait_for(
                            check_schedule_reply(candidate, navigator, pool),
                            timeout=CANDIDATE_PROCESSING_TIMEOUT,
                        )
                        await broadcast_log("info", f"[{boss_chat_name}] 约面回复处理 → {reply_status}")
                    else:
                        await broadcast_log("warning", f"[{boss_chat_name}] 未读列表未找到，跳过")
                except RiskControlDetected:
                    raise
                except InterviewCardFailure as e:
                    # 熔断策略 X：面试卡片失败 → Agent 立即停机
                    await broadcast_log("error", f"[{e.candidate_name}] 面试卡片发送失败，Agent 已停机: {e.reason}")
                    save_interrupt_record(
                        reason="interview_card_failure",
                        current_candidate=_current_context.get("current_candidate") if _current_context else None,
                        pending_candidates=_current_context.get("pending_candidates", []) if _current_context else [],
                        misclicked_candidates=_current_context.get("misclicked_candidates", []) if _current_context else [],
                    )
                    from src.notify import notify_event
                    # 查询面试官姓名（best-effort，失败也不影响通知）
                    interviewer_name = "未指定"
                    try:
                        async with pool.acquire() as conn:
                            async with conn.cursor(aiomysql.DictCursor) as cur:
                                await cur.execute(
                                    "SELECT j.hr_interviewer_id, i.name AS interviewer_name "
                                    "FROM candidates c "
                                    "LEFT JOIN jd_positions j ON c.position_name = j.name "
                                    "LEFT JOIN interviewers i ON j.hr_interviewer_id = i.id "
                                    "WHERE c.id = %s",
                                    (candidate["id"],),
                                )
                                row = await cur.fetchone()
                                if row and row.get("interviewer_name"):
                                    interviewer_name = row["interviewer_name"]
                    except Exception:
                        pass
                    await notify_event("warning_interview_card_failed", {
                        "candidate": e.candidate_name,
                        "position": e.position,
                        "slot": e.slot,
                        "interviewer": interviewer_name,
                        "reason": e.reason,
                    })
                    _agent_running = False
                    _current_context = None
                    return
                except asyncio.TimeoutError:
                    # 超时视为面试卡片失败的一种形态（超时期间 UI 未推进）→ 同样停机
                    await broadcast_log(
                        "error",
                        f"[{boss_chat_name}] scheduling_interview 处理超过 {CANDIDATE_PROCESSING_TIMEOUT}s 无响应，Agent 已停机",
                    )
                    async with pool.acquire() as conn:
                        async with conn.cursor(aiomysql.DictCursor) as cur:
                            await cur.execute(
                                "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                                (candidate["id"],),
                            )
                    save_interrupt_record(
                        reason="interview_card_timeout",
                        current_candidate=_current_context.get("current_candidate") if _current_context else None,
                        pending_candidates=_current_context.get("pending_candidates", []) if _current_context else [],
                        misclicked_candidates=_current_context.get("misclicked_candidates", []) if _current_context else [],
                    )
                    from src.notify import notify_event
                    await notify_event("warning_interview_card_failed", {
                        "candidate": boss_chat_name,
                        "position": position_name,
                        "slot": None,
                        "interviewer": "未指定",
                        "reason": f"超过 {CANDIDATE_PROCESSING_TIMEOUT}s 无响应，强制中断",
                    })
                    _agent_running = False
                    _current_context = None
                    return
                except Exception as e:
                    await broadcast_log("error", f"[{boss_chat_name}] scheduling_interview 处理异常: {e}")
                await navigator.refresh_page()
                processed_count += 1
                if pending:
                    delay = random.uniform(pacing.candidate_delay_min, pacing.candidate_delay_max)
                    await asyncio.sleep(delay)
                continue

            # interview_card_sent 特殊处理：检测候选人是否已接受面试邀请
            if candidate["status"] == "interview_card_sent":
                await broadcast_log("info", f"[{boss_chat_name}] 检测到未读，检查面试邀请接受状态...")
                try:
                    navigator._capture.activate_window()
                    await asyncio.sleep(0.5)
                    await navigator.reset_to_unread()
                    click_result, _ = await navigator.click_candidate(boss_chat_name)
                    if click_result == "ok":
                        from src.graph.nodes import _check_interview_accepted
                        accepted = await _check_interview_accepted(navigator)
                        if accepted:
                            from src.llm.prompts import INTERVIEW_CONFIRM_MESSAGE
                            await navigator.send_message(INTERVIEW_CONFIRM_MESSAGE)
                            # 查询面试时间和面试官姓名（用于钉钉通知）
                            interview_time = "未记录"
                            interviewer_name = "未指定"
                            async with pool.acquire() as conn:
                                async with conn.cursor(aiomysql.DictCursor) as cur:
                                    await cur.execute(
                                        "UPDATE candidates SET status = 'interview_confirmed', updated_at = NOW() WHERE id = %s",
                                        (candidate["id"],),
                                    )
                                    # best-effort 查询面试时间 + 面试官
                                    try:
                                        await cur.execute(
                                            "SELECT s.date, s.start_time, s.end_time, i.name AS interviewer_name "
                                            "FROM interview_slots s "
                                            "LEFT JOIN interviewers i ON s.interviewer_id = i.id "
                                            "WHERE s.candidate_id = %s AND s.status = 'scheduled' "
                                            "ORDER BY s.date DESC LIMIT 1",
                                            (candidate["id"],),
                                        )
                                        slot_row = await cur.fetchone()
                                        if slot_row:
                                            interview_time = f"{slot_row['date']} {str(slot_row['start_time'])[:5]}"
                                            if slot_row.get("interviewer_name"):
                                                interviewer_name = slot_row["interviewer_name"]
                                    except Exception:
                                        pass
                            await broadcast_log("info", f"[{boss_chat_name}] ✓ 候选人已接受，已发送公司介绍")
                            from src.notify import notify_event
                            await notify_event("interview_confirmed", {
                                "candidate": boss_chat_name,
                                "candidate_id": candidate["id"],
                                "position": position_name,
                                "interview_time": interview_time,
                                "interviewer": interviewer_name,
                            })
                        else:
                            await broadcast_log("info", f"[{boss_chat_name}] 候选人尚未接受面试邀请")
                    else:
                        await broadcast_log("warning", f"[{boss_chat_name}] 未读列表未找到，跳过")
                except RiskControlDetected:
                    raise
                except Exception as e:
                    await broadcast_log("error", f"[{boss_chat_name}] interview_card_sent 处理异常: {e}")
                await navigator.refresh_page()
                processed_count += 1
                if pending:
                    delay = random.uniform(pacing.candidate_delay_min, pacing.candidate_delay_max)
                    await asyncio.sleep(delay)
                continue

            # 更新当前上下文（用于中断时保存）
            _current_context = {
                "reason": "user_stop",
                "current_candidate": {
                    "boss_chat_name": boss_chat_name,
                    "position_name": position_name,
                    "candidate_id": candidate["id"],
                    "status": candidate["status"],
                },
                "pending_candidates": list(pending),
                "misclicked_candidates": list(misclicked),
            }

            # invoke 图
            await broadcast_log("info", f"处理候选人: {boss_chat_name}（状态: {candidate['status']}）")
            initial_state = {
                "candidate_id": candidate["id"],
                "boss_chat_name": boss_chat_name,
                "position_name": position_name,
                "status": candidate["status"],
            }

            try:
                graph_result = await asyncio.wait_for(
                    graph.ainvoke(initial_state),
                    timeout=CANDIDATE_PROCESSING_TIMEOUT,
                )
            except asyncio.TimeoutError:
                await broadcast_log("error", f"{boss_chat_name} 处理超时({CANDIDATE_PROCESSING_TIMEOUT}s)，跳过")
                await navigator.refresh_page()
                continue
            except RiskControlDetected:
                _current_context["reason"] = "risk_control"
                save_interrupt_record(**_current_context)
                await broadcast_log("error", "⚠️ BOSS 直聘触发风控验证，Agent 已暂停。请手动完成验证后重启 Agent。")
                from src.notify import notify_event
                await notify_event("risk_control", {
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "screenshot_path": "",
                })
                raise
            except Exception as e:
                await broadcast_log("error", f"{boss_chat_name} 处理异常: {e}")
                await navigator.refresh_page()
                continue

            # defer 防护：去「全部」列表找
            if graph_result.get("defer"):
                misclicked_name = graph_result.get("misclicked_name")
                if misclicked_name and misclicked_name not in misclicked:
                    misclicked.append(misclicked_name)
                    await broadcast_log("info", f"记录误点候选人: {misclicked_name}，稍后补偿处理")

                defer_count[name] = defer_count.get(name, 0) + 1
                if defer_count[name] >= MAX_DEFER_PER_CANDIDATE:
                    await broadcast_log("warning", f"{boss_chat_name} defer 超过 {MAX_DEFER_PER_CANDIDATE} 次，跳过本轮")
                else:
                    await broadcast_log("info", f"{boss_chat_name} 未读中未找到，尝试从全部列表定位...")
                    all_click = await navigator.click_candidate_in_all(boss_chat_name)
                    if all_click == "ok":
                        try:
                            retry_state = {
                                "candidate_id": candidate["id"],
                                "boss_chat_name": boss_chat_name,
                                "position_name": position_name,
                                "status": candidate["status"],
                                "skip_navigation": True,
                            }
                            retry_result = await asyncio.wait_for(
                                graph.ainvoke(retry_state),
                                timeout=CANDIDATE_PROCESSING_TIMEOUT,
                            )
                            await broadcast_log("info", f"{boss_chat_name} 全部列表重试完成 → {retry_result.get('status', '?')}")
                            await navigator.refresh_page()
                        except asyncio.TimeoutError:
                            await broadcast_log("error", f"{boss_chat_name} 全部列表重试超时，跳过")
                            await navigator.refresh_page()
                        except RiskControlDetected:
                            _current_context["reason"] = "risk_control"
                            save_interrupt_record(**_current_context)
                            from src.notify import notify_event
                            await notify_event("risk_control", {
                                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "screenshot_path": "",
                            })
                            raise
                        except Exception as e:
                            await broadcast_log("error", f"{boss_chat_name} 全部列表重试异常: {e}")
                    else:
                        await broadcast_log("warning", f"{boss_chat_name} 全部列表也未找到，跳过")
                continue

            await broadcast_log("info", f"{boss_chat_name} 处理完成 → {graph_result.get('status', '?')}")
            _last_heartbeat = datetime.now()

            # 刷新页面，清除当前对话占位
            await navigator.refresh_page()

            # 节奏控制
            processed_count += 1

            if pending:
                # 候选人间随机延时
                delay = random.uniform(pacing.candidate_delay_min, pacing.candidate_delay_max)
                await asyncio.sleep(delay)

                # 批次休息
                if processed_count >= pacing.batch_size:
                    if not _agent_running:
                        break
                    rest = random.uniform(pacing.batch_rest_min, pacing.batch_rest_max)
                    await broadcast_log("info", f"批次休息中，{int(rest)} 秒后继续...")
                    await asyncio.sleep(rest)
                    processed_count = 0

        return misclicked

    async def _compensate_misclicked(misclicked: list[str]):
        """补偿处理误点的候选人"""
        if not misclicked:
            return

        await broadcast_log("info", f"开始补偿处理 {len(misclicked)} 位误点候选人...")
        for mc_name in misclicked:
            mc_boss_name, mc_position = split_scan_name(mc_name)
            if not mc_position:
                mc_boss_name = mc_name
                mc_position = ""

            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    from src.db.crud import is_position_active
                    if not await is_position_active(cur, mc_position):
                        await broadcast_log("info", f"补偿跳过 {mc_boss_name}（岗位「{mc_position or '未识别'}」未在系统中配置）")
                        continue

                    mc_candidate = await get_or_create_candidate(cur, mc_boss_name, mc_position)

            if mc_candidate["status"] in {s.value for s in CandidateStatus.terminal_statuses()}:
                await broadcast_log("info", f"补偿跳过 {mc_boss_name}（终态: {mc_candidate['status']}）")
                continue

            if mc_candidate["status"] == CandidateStatus.PENDING_APPROVAL.value:
                await broadcast_log("info", f"补偿跳过 {mc_boss_name}（等待审批）")
                continue

            await broadcast_log("info", f"补偿处理: {mc_boss_name}（从全部列表定位）")
            click_result = await navigator.click_candidate_in_all(mc_boss_name)
            if click_result != "ok":
                await broadcast_log("warning", f"补偿处理: {mc_boss_name} 在全部列表中未找到，跳过")
                continue

            mc_state = {
                "candidate_id": mc_candidate["id"],
                "boss_chat_name": mc_boss_name,
                "position_name": mc_position,
                "status": mc_candidate["status"],
            }

            try:
                mc_result = await asyncio.wait_for(
                    graph.ainvoke(mc_state),
                    timeout=CANDIDATE_PROCESSING_TIMEOUT,
                )
                await broadcast_log("info", f"补偿完成: {mc_boss_name} → {mc_result.get('status', '?')}")
                await navigator.refresh_page()
            except asyncio.TimeoutError:
                await broadcast_log("error", f"补偿处理 {mc_boss_name} 超时，跳过")
                await navigator.refresh_page()
            except RiskControlDetected:
                raise
            except Exception as e:
                await broadcast_log("error", f"补偿处理 {mc_boss_name} 异常: {e}")

    async def _remind_timeout_candidates():
        """超时催促 scheduling_interview 候选人"""
        pacing = config.pacing
        timeout_minutes = getattr(pacing, "schedule_timeout_minutes", 120)
        max_reminders = getattr(pacing, "schedule_max_reminders", 2)

        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT * FROM candidates "
                    "WHERE status = 'scheduling_interview' "
                    "AND schedule_last_sent_at < NOW() - INTERVAL %s MINUTE",
                    (timeout_minutes,),
                )
                timeout_candidates = await cur.fetchall()

        if not timeout_candidates:
            return

        await broadcast_log("info", f"超时催促: {len(timeout_candidates)} 位候选人超时未回复")
        from src.graph.nodes import check_schedule_reply
        from src.llm.prompts import SCHEDULE_REMINDER_TEMPLATE

        for tc in timeout_candidates:
            tc_name = tc["boss_chat_name"]
            tc_id = tc["id"]
            tc_position = tc.get("position_name", "")

            history = tc.get("schedule_dialog_history")
            if isinstance(history, str):
                import json as _json
                history = _json.loads(history)
            if not history:
                history = []
            agent_msg_count = sum(1 for m in history if m.get("role") == "agent")
            reminder_count = max(0, agent_msg_count - 1)

            if reminder_count >= max_reminders:
                async with pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute(
                            "UPDATE candidates SET status = 'pending_approval', updated_at = NOW() WHERE id = %s",
                            (tc_id,),
                        )
                await broadcast_log("info", f"[{tc_name}] 催促{max_reminders}次仍无回复，转人工")
                continue

            click_r = await navigator.click_candidate_in_all(tc_name)
            if click_r != "ok":
                await broadcast_log("warning", f"[{tc_name}] 全部列表未找到，跳过催促")
                continue

            result_status = await check_schedule_reply(tc, navigator, pool)
            if result_status == "no_reply":
                from datetime import date as _date
                today_d = _date.today()
                end_d = today_d + timedelta(days=14)

                async with pool.acquire() as conn:
                    async with conn.cursor(aiomysql.DictCursor) as cur:
                        await cur.execute(
                            "SELECT j.hr_name FROM jd_positions j WHERE j.title = %s AND j.is_active = 1",
                            (tc_position,),
                        )
                        jd_r = await cur.fetchone()
                        if jd_r and jd_r.get("hr_name"):
                            await cur.execute(
                                "SELECT id, interview_schedule FROM jd_positions WHERE title = %s AND is_active = 1",
                                (tc_position,),
                            )
                            jd_full = await cur.fetchone()
                            await cur.execute(
                                "SELECT id FROM interviewers WHERE name = %s AND is_active = 1",
                                (jd_r["hr_name"],),
                            )
                            iv_r = await cur.fetchone()
                            if iv_r and jd_full:
                                import json as _json3
                                schedule_rules = jd_full.get("interview_schedule")
                                if isinstance(schedule_rules, str):
                                    schedule_rules = _json3.loads(schedule_rules)
                                await cur.execute(
                                    "SELECT date, start_time, end_time FROM interview_slots "
                                    "WHERE interviewer_id = %s AND date >= %s AND date <= %s AND status = 'scheduled'",
                                    (iv_r["id"], today_d.isoformat(), end_d.isoformat()),
                                )
                                occ = await cur.fetchall()
                                from src.graph.nodes import _compute_available_slots, _format_time_slots
                                remaining = _compute_available_slots(schedule_rules or [], occ, today_d, end_d)
                                if remaining:
                                    slots_text = _format_time_slots(remaining)
                                    reminder_msg = SCHEDULE_REMINDER_TEMPLATE.format(time_slots=slots_text)
                                    await navigator.send_message(reminder_msg)
                                    import json as _json2
                                    from datetime import datetime as _dt
                                    now_s = _dt.now().isoformat(timespec="seconds")
                                    history.append({"role": "agent", "content": reminder_msg, "round": reminder_count + 2, "ts": now_s})
                                    await cur.execute(
                                        "UPDATE candidates SET schedule_dialog_history = %s, "
                                        "schedule_last_sent_at = NOW(), updated_at = NOW() WHERE id = %s",
                                        (_json2.dumps(history, ensure_ascii=False), tc_id),
                                    )
                                    await broadcast_log("info", f"[{tc_name}] 已发送催促消息（第{reminder_count + 1}次）")

            await asyncio.sleep(random.uniform(3, 6))
            await navigator.refresh_page()

    async def _greet_recommended():
        """推荐打招呼"""
        from src.db.crud import get_setting, set_setting
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                recommend_enabled = await get_setting(cur, "recommend_enabled")
                if recommend_enabled == "1":
                    # 取第一个活跃岗位作为推荐页筛选目标
                    await cur.execute(
                        "SELECT title FROM jd_positions WHERE is_active = 1 ORDER BY created_at ASC LIMIT 1"
                    )
                    pos_row = await cur.fetchone()
                    target_position = pos_row["title"] if pos_row else None

                    await broadcast_log("info", "开始推荐打招呼...")
                    greet_result = await navigator.greet_recommended(target_position=target_position)
                    if greet_result["vip_exhausted"]:
                        await set_setting(cur, "recommend_enabled", "0")
                        await conn.commit()
                        await broadcast_log("warning", "⚠️ VIP 权益不足，推荐打招呼已暂停，请升级后在控制台恢复")
                        from src.notify import notify_event
                        await notify_event("warning_vip_insufficient", {
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        })
                    else:
                        await broadcast_log("info", f"推荐打招呼完成: 成功 {greet_result['completed']} 次")
                else:
                    await broadcast_log("info", "推荐打招呼已关闭（VIP 不足），跳过")

    # 首轮扫描
    try:
        await _run_one_round()
    except RiskControlDetected:
        _agent_running = False
        return
    except asyncio.CancelledError:
        if _current_context:
            save_interrupt_record(**_current_context)
        raise
    except Exception as e:
        from src.api.ws import broadcast_log
        await broadcast_log("error", f"首轮扫描异常: {e}")

    # 轮询循环
    await broadcast_log("info", f"进入轮询模式，间隔 {interval} 秒")
    while _agent_running:
        _next_check = datetime.now() + timedelta(seconds=interval)
        _last_heartbeat = _next_check
        await asyncio.sleep(interval)
        if not _agent_running:
            break
        _last_heartbeat = datetime.now()
        try:
            await _run_one_round()
        except RiskControlDetected:
            _agent_running = False
            return
        except asyncio.CancelledError:
            if _current_context:
                save_interrupt_record(**_current_context)
            raise
        except Exception as e:
            from src.api.ws import broadcast_log
            await broadcast_log("error", f"扫描异常: {e}")


def _on_agent_done(task: asyncio.Task):
    global _agent_running
    _agent_running = False
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc:
        import asyncio as _aio
        from src.api.ws import broadcast_log
        from src.notify import notify_event
        loop = _aio.get_event_loop()
        loop.create_task(broadcast_log("error", f"Agent 异常退出: {exc}"))
        loop.create_task(notify_event("agent_error", {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "reason": f"Agent 异常退出: {type(exc).__name__}: {exc}",
            "context": "主循环 asyncio Task 抛出未捕获异常",
            "exc_type": type(exc).__name__,
        }))
        log.error("agent_task_crashed", error=str(exc))


async def _watchdog():
    """后台心跳监控：每 60 秒检查一次，超时则自动强制停止 Agent"""
    global _agent_running, _agent_task, _next_check, _last_heartbeat, _force_stopped
    from src.api.ws import broadcast_log

    while _agent_running:
        await asyncio.sleep(60)
        if not _agent_running or not _last_heartbeat:
            break
        elapsed = (datetime.now() - _last_heartbeat).total_seconds()
        if elapsed > HEARTBEAT_STALE_SECONDS:
            log.warning("watchdog_triggered", elapsed=int(elapsed))
            await broadcast_log("error", f"Agent 超过 {int(elapsed)} 秒无响应，看门狗自动停止")
            from src.notify import notify_event
            await notify_event("agent_error", {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "reason": f"看门狗心跳超时 (>{int(elapsed)}s)",
                "context": "主循环长时间无进展，可能是 LLM 服务异常或 UI 卡死",
                "exc_type": "watchdog_timeout",
            })

            _agent_running = False
            _next_check = None
            if _agent_task and not _agent_task.done():
                _agent_task.cancel()
                try:
                    await asyncio.wait_for(_agent_task, timeout=5.0)
                except (asyncio.CancelledError, asyncio.TimeoutError):
                    pass
            _agent_task = None
            _last_heartbeat = None
            _force_stopped = True

            # 将浏览器切到前台，让用户看到弹窗
            try:
                from src.utils.window import activate_app
                activate_app("Chrome")
            except Exception:
                pass


@router.post("/start")
async def start_agent():
    global _agent_task, _agent_running, _watchdog_task, _force_stopped, _last_heartbeat

    if _agent_running and _agent_task and not _agent_task.done():
        return {"status": "already_running", "message": "Agent 已在运行中"}

    _force_stopped = False
    _last_heartbeat = datetime.now()
    _agent_task = asyncio.create_task(_start_and_scan())
    _agent_task.add_done_callback(_on_agent_done)

    if _watchdog_task is None or _watchdog_task.done():
        _watchdog_task = asyncio.create_task(_watchdog())

    from src.notify import notify_event
    await notify_event("agent_lifecycle", {
        "action": "started",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })

    return {"status": "started", "message": "Agent 启动中..."}


@router.post("/stop")
async def stop_agent():
    global _agent_running, _agent_task, _next_check
    from src.api.ws import broadcast_log

    _agent_running = False
    _next_check = None
    if _agent_task and not _agent_task.done():
        _agent_task.cancel()
        try:
            await _agent_task
        except asyncio.CancelledError:
            pass
    _agent_task = None
    await broadcast_log("info", "Agent 已停止")

    from src.notify import notify_event
    await notify_event("agent_lifecycle", {
        "action": "stopped",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })

    return {"status": "stopped", "message": "Agent 已停止"}


@router.get("/status")
async def get_status():
    possibly_stuck = False
    if _last_heartbeat and _agent_running:
        elapsed = (datetime.now() - _last_heartbeat).total_seconds()
        possibly_stuck = elapsed > HEARTBEAT_STALE_SECONDS
    return {
        "agent": "running" if _agent_running else "stopped",
        "next_check": _next_check.isoformat() if _next_check else None,
        "last_heartbeat": _last_heartbeat.isoformat() if _last_heartbeat else None,
        "possibly_stuck": possibly_stuck,
        "force_stopped": _force_stopped,
    }


@router.post("/clear-force-stopped")
async def clear_force_stopped():
    """前端确认后清除 force_stopped 标记"""
    global _force_stopped
    _force_stopped = False
    return {"status": "ok"}
