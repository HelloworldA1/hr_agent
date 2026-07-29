"""
钉钉消息模板构造。

所有 build_* 函数返回钉钉标准消息体（含 msgtype, text/markdown, at 字段）。
需要 @ 的事件在 payload["at"]["atMobiles"] 里传手机号，
同时 messages.py 会在正文里自动追加 `@手机号` 字符串，否则钉钉不会真的 @ 到人。
"""

from typing import Iterable


def _at_block(mobiles: Iterable[str] | None) -> dict:
    """构造钉钉 at 字段。"""
    mobiles_list = [str(m).strip() for m in (mobiles or []) if str(m).strip()]
    return {"atMobiles": mobiles_list, "isAtAll": False}


def _at_suffix(mobiles: Iterable[str] | None) -> str:
    """在 Markdown/Text 正文末尾拼接 @手机号 字符串（钉钉 @ 的必要条件）。"""
    mobiles_list = [str(m).strip() for m in (mobiles or []) if str(m).strip()]
    if not mobiles_list:
        return ""
    return " " + " ".join(f"@{m}" for m in mobiles_list)


def _markdown(title: str, text: str, mobiles: Iterable[str] | None = None) -> dict:
    """构造钉钉 markdown 消息体。"""
    return {
        "msgtype": "markdown",
        "markdown": {"title": title, "text": text + _at_suffix(mobiles)},
        "at": _at_block(mobiles),
    }


def _text(content: str, mobiles: Iterable[str] | None = None) -> dict:
    """构造钉钉 text 消息体。"""
    return {
        "msgtype": "text",
        "text": {"content": content + _at_suffix(mobiles)},
        "at": _at_block(mobiles),
    }


# ----- 业务事件 -----

def build_risk_control(timestamp: str, screenshot_path: str = "") -> dict:
    text = (
        "### ⚠️ BOSS 直聘风控警报\n\n"
        "Agent 检测到风控页面，已自动停止运行。\n\n"
        f"- **时间**：{timestamp}\n"
    )
    if screenshot_path:
        text += f"- **截图**：`{screenshot_path}`\n"
    text += "- **处理方式**：请退出登录，再重新登录 BOSS 直聘客户端，然后重启 Agent"
    return _markdown("BOSS 直聘风控警报", text)


def build_interview_confirmed(
    candidate: str,
    position: str,
    interview_time: str,
    interviewer: str,
    mobiles: Iterable[str] | None = None,
) -> dict:
    text = (
        "### ✅ 候选人已确认面试\n\n"
        f"- **候选人**：{candidate}\n"
        f"- **岗位**：{position}\n"
        f"- **面试时间**：{interview_time}\n"
        f"- **面试官**：{interviewer}\n\n"
        "候选人已在 BOSS 直聘中接受面试邀请，系统已自动发送公司介绍。"
    )
    return _markdown("候选人已确认面试", text, mobiles)


def build_agent_error(
    timestamp: str,
    reason: str,
    context: str = "",
    mobiles: Iterable[str] | None = None,
) -> dict:
    content = (
        "Agent 出现异常，已尝试自动恢复。\n"
        f"时间：{timestamp}\n"
        f"原因：{reason}"
    )
    if context:
        content += f"\n上下文：{context}"
    return _text(content, mobiles)


def build_agent_lifecycle(action: str, timestamp: str) -> dict:
    """action: 'started' | 'stopped'"""
    verb = "已启动，开始扫描 BOSS 直聘未读消息" if action == "started" else "已停止运行"
    return _text(f"Agent {verb}。\n时间：{timestamp}")


def build_daily_summary(date: str, stats: dict) -> dict:
    text = (
        f"### 📊 招聘日报（{date}）\n\n"
        f"- 今日新增候选人：**{stats.get('newToday', 0)}**\n"
        f"- 待审批：**{stats.get('pendingApproval', 0)}**\n"
        f"- 已发送面试邀请：**{stats.get('interviewed', 0)}**\n"
        f"- 进行中：**{stats.get('inProgress', 0)}**\n"
        f"- 已归档：**{stats.get('archived', 0)}**"
    )
    return _markdown(f"招聘日报（{date}）", text)


# ----- 待处理告警 -----

def build_warning_interview_card_failed(
    candidate: str,
    position: str,
    slot: tuple | None,
    interviewer: str,
    reason: str,
    mobiles: Iterable[str] | None = None,
) -> dict:
    if slot:
        date, start, end = slot
        slot_str = f"{date} {start} - {end}"
        recommend_time = f"{date} {start}"
    else:
        slot_str = "未确定"
        recommend_time = "对话中确认的时间"
    text = (
        "### ⚠️ 面试卡片发送失败 — Agent 已自动停止\n\n"
        f"**候选人**：{candidate}\n"
        f"**岗位**：{position}\n"
        f"**已约定时间**：{slot_str}\n"
        f"**面试官**：{interviewer}\n"
        f"**失败原因**：`{reason}`\n\n"
        "**⚠️ Agent 已自动停止**：为避免连续失败，系统在检测到面试卡片发送失败时会自动停机，请人工排查后重启。\n\n"
        "**处理步骤**：\n"
        f"1. 登录 BOSS APP，打开与{candidate}的对话\n"
        f"2. 手动发送面试邀请卡片，时间选择：**{recommend_time}**\n"
        "3. 候选人状态已改为人工介入，重启后不会自动再处理该候选人"
    )
    return _markdown("面试卡片发送失败", text, mobiles)


def build_warning_no_available_slot(
    candidate: str,
    position: str,
    interviewer: str,
    range_start: str,
    range_end: str,
    mobiles: Iterable[str] | None = None,
) -> dict:
    text = (
        "### ⚠️ 排班已满，请自行与候选者协商时间\n\n"
        f"**候选人**：{candidate}\n"
        f"**岗位**：{position}\n"
        f"**面试官**：{interviewer}\n"
        f"**已检查范围**：{range_start} 至 {range_end}\n\n"
        "未找到任何空闲时段，候选人已转人工（状态：`pending_approval`）。\n\n"
        "**处理步骤**：\n"
        "1. 请自行在 BOSS APP 内与该候选人协商面试时间\n"
        "2. 后续系统将不再处理该候选人，请注意"
    )
    return _markdown("排班已满", text, mobiles)


def build_warning_vip_insufficient(timestamp: str) -> dict:
    text = (
        "### ⚠️ BOSS 直聘 VIP 权益不足\n\n"
        "推荐打招呼功能因权益不足已自动暂停。\n\n"
        f"**时间**：{timestamp}\n\n"
        "**处理方式**（二选一）：\n"
        "- 续费 BOSS 直聘 VIP 后，到设置页开启「推荐打招呼」\n"
        "- 或长期关闭：设置页保持「推荐打招呼」为关\n\n"
        "在处理前，Agent 会继续处理常规未读消息，仅\"推荐\"功能停用。"
    )
    return _markdown("VIP 权益不足", text)


def build_warning_boss_window_missing(timestamp: str) -> dict:
    text = (
        "### ⚠️ 未检测到 BOSS 直聘窗口\n\n"
        "Agent 启动失败：未在桌面找到 BOSS 直聘客户端。\n\n"
        f"**时间**：{timestamp}\n\n"
        "**可能原因**：\n"
        "- BOSS 直聘客户端未打开\n"
        "- 客户端已崩溃\n"
        "- 客户端窗口被最小化或隐藏（部分平台）\n\n"
        "**处理步骤**：\n"
        "1. 打开 BOSS 直聘桌面客户端\n"
        "2. 确保登录状态正常\n"
        "3. 回到系统前端，点「启动 Agent」"
    )
    return _markdown("未检测到 BOSS 窗口", text)


# 【临时改动 · 2026-07-17】=============================================================
# 候选人确认时间后，暂时不走自动 send_interview_card，改为发钉钉通知让 HR 手动补卡片。
# 恢复方式：把 nodes.py 里的临时新逻辑改回原逻辑，同时删掉此函数（或保留也无害）
def build_warning_candidate_confirmed_manual(
    candidate: str,
    position: str,
    interviewer: str,
    slot: tuple | None,
    mobiles: Iterable[str] | None = None,
) -> dict:
    if slot:
        date, start, end = slot
        slot_str = f"{date} {start} - {end}"
    else:
        slot_str = "未确定"
    text = (
        "### 📩 候选人已确认面试时间 — 需人工发送面试卡片\n\n"
        f"**候选人**：{candidate}\n"
        f"**岗位**：{position}\n"
        f"**确认时间**：{slot_str}\n"
        f"**面试官**：{interviewer}\n\n"
        "**⚠️ 临时流程**：Agent 已跳过自动发送面试卡片，请**手动在 BOSS APP 内发面试邀请卡片**。\n\n"
        "**处理步骤**：\n"
        f"1. 登录 BOSS APP，打开与{candidate}的对话\n"
        f"2. 手动发送面试邀请卡片，时间选择：**{slot_str}**\n"
        f"3. 候选人状态已改为 `pending_approval`，人工处理完毕后可在前端归档"
    )
    return _markdown("候选人确认时间待人工发卡", text, mobiles)
# ==================================================================================


# ----- 测试消息 -----

def build_test_message() -> dict:
    return _text("[测试] 钉钉集成正常。这是从 backend/tools/test_dingtalk.py 发送的验证消息。")
