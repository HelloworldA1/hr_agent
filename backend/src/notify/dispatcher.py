"""
钉钉通知调度中心。

对外唯一入口：`notify_event(event_type, payload)`

职责：
1. 读配置：`dingtalk.enabled` 与 `dingtalk.events.<event_type>` 双开关
2. 读 .env：`DINGTALK_WEBHOOK_URL` 与 `DINGTALK_SECRET`（缺失则静默跳过）
3. 按事件类型构造 dedup_key、TTL、消息体、@手机号
4. 交给 DingTalkClient 发送，全程 try/except 不外抛

事件类型（event_type 字符串）与配置项 dingtalk.events.<key> 一一对应：
- risk_control
- interview_confirmed
- agent_error
- agent_lifecycle
- daily_summary
- warning_interview_card_failed
- warning_no_available_slot
- warning_vip_insufficient
- warning_boss_window_missing
"""

import os

from src.notify.dingtalk import DingTalkClient
from src.notify import messages as msg_builder
from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("notify.dispatcher")

_client: DingTalkClient | None = None


def _get_client() -> DingTalkClient | None:
    """惰性构造 client；URL/secret 缺失时返回 None（对应"静默跳过"降级）。"""
    global _client
    if _client is not None:
        return _client
    url = os.environ.get("DINGTALK_WEBHOOK_URL", "").strip()
    secret = os.environ.get("DINGTALK_SECRET", "").strip()
    if not url or not secret:
        log.info("dingtalk_env_missing_skip", url_set=bool(url), secret_set=bool(secret))
        return None
    _client = DingTalkClient(url, secret)
    return _client


def _dt_config() -> dict | None:
    """返回 settings.yaml 里的 dingtalk 配置 dict，缺失返回 None。"""
    try:
        cfg = load_config()
        dt = getattr(cfg, "dingtalk", None)
        if dt is None:
            return None
        # pydantic 模型转 dict
        if hasattr(dt, "model_dump"):
            return dt.model_dump()
        if hasattr(dt, "dict"):
            return dt.dict()
        return dict(dt)
    except Exception as e:
        log.warning("dingtalk_config_load_failed", error=str(e))
        return None


def _is_event_enabled(dt_cfg: dict, event_type: str) -> bool:
    if not dt_cfg.get("enabled", False):
        return False
    events = dt_cfg.get("events", {}) or {}
    return bool(events.get(event_type, False))


def _mentions_for(dt_cfg: dict, key: str) -> list[str]:
    mentions = dt_cfg.get("mentions", {}) or {}
    return list(mentions.get(key, []) or [])


# 事件类型 → (消息构造器, dedup_builder(payload) -> (key, ttl) 或 None)
# dedup_builder 返回 None 表示不去重
def _build_message(event_type: str, payload: dict, dt_cfg: dict) -> tuple[dict, tuple | None, int]:
    """
    根据 event_type + payload 构造消息、dedup_key、TTL。
    返回 (message_body, dedup_key or None, ttl_seconds)
    """
    if event_type == "risk_control":
        body = msg_builder.build_risk_control(
            timestamp=payload["timestamp"],
            screenshot_path=payload.get("screenshot_path", ""),
        )
        return body, None, 0  # 不去重

    if event_type == "interview_confirmed":
        mobiles = _mentions_for(dt_cfg, "interview_confirmed")
        body = msg_builder.build_interview_confirmed(
            candidate=payload["candidate"],
            position=payload["position"],
            interview_time=payload["interview_time"],
            interviewer=payload["interviewer"],
            mobiles=mobiles,
        )
        return body, ("interview_confirmed", payload.get("candidate_id")), 3600

    if event_type == "agent_error":
        mobiles = _mentions_for(dt_cfg, "agent_error")
        body = msg_builder.build_agent_error(
            timestamp=payload["timestamp"],
            reason=payload["reason"],
            context=payload.get("context", ""),
            mobiles=mobiles,
        )
        # 按错误类型去重 10 分钟
        return body, ("agent_error", payload.get("exc_type", "unknown")), 600

    if event_type == "agent_lifecycle":
        body = msg_builder.build_agent_lifecycle(
            action=payload["action"],
            timestamp=payload["timestamp"],
        )
        return body, None, 0  # 不去重

    if event_type == "daily_summary":
        body = msg_builder.build_daily_summary(
            date=payload["date"],
            stats=payload["stats"],
        )
        return body, ("daily_summary", payload["date"]), 24 * 3600

    if event_type == "warning_interview_card_failed":
        mobiles = _mentions_for(dt_cfg, "interview_card_failed")
        body = msg_builder.build_warning_interview_card_failed(
            candidate=payload["candidate"],
            position=payload["position"],
            slot=payload.get("slot"),
            interviewer=payload.get("interviewer", "未指定"),
            reason=payload["reason"],
            mobiles=mobiles,
        )
        return body, None, 0  # 不去重

    if event_type == "warning_no_available_slot":
        mobiles = _mentions_for(dt_cfg, "no_available_slot")
        body = msg_builder.build_warning_no_available_slot(
            candidate=payload["candidate"],
            position=payload["position"],
            interviewer=payload["interviewer"],
            range_start=payload["range_start"],
            range_end=payload["range_end"],
            mobiles=mobiles,
        )
        return body, None, 0  # 不去重（每人一条）

    if event_type == "warning_vip_insufficient":
        body = msg_builder.build_warning_vip_insufficient(timestamp=payload["timestamp"])
        return body, ("vip_insufficient",), 24 * 3600

    if event_type == "warning_boss_window_missing":
        body = msg_builder.build_warning_boss_window_missing(timestamp=payload["timestamp"])
        return body, ("boss_window_missing",), 60 * 60

    # 【临时改动 · 2026-07-17】====================================================
    # 候选人确认时间 → 通知 HR 手动发面试卡片。不去重（每人都要处理）
    if event_type == "warning_candidate_confirmed_manual":
        mobiles = _mentions_for(dt_cfg, "candidate_confirmed_manual") or _mentions_for(dt_cfg, "interview_card_failed")
        body = msg_builder.build_warning_candidate_confirmed_manual(
            candidate=payload["candidate"],
            position=payload["position"],
            interviewer=payload.get("interviewer", "未指定"),
            slot=payload.get("slot"),
            mobiles=mobiles,
        )
        return body, None, 0
    # =============================================================================

    raise ValueError(f"未知的 event_type: {event_type}")


async def notify_event(event_type: str, payload: dict) -> None:
    """
    统一通知入口。fire-and-forget：任何异常都被吞在内部。

    调用方式：
        await notify_event("risk_control", {"timestamp": "...", "screenshot_path": "..."})

    如果配置未启用 / URL 未设置 / 事件被关，静默跳过并只记 info 日志。
    """
    try:
        dt_cfg = _dt_config()
        if not dt_cfg:
            return
        if not _is_event_enabled(dt_cfg, event_type):
            return
        client = _get_client()
        if client is None:
            return
        try:
            body, dedup_key, ttl = _build_message(event_type, payload, dt_cfg)
        except Exception as e:
            log.warning("dingtalk_build_message_failed", event=event_type, error=str(e))
            return
        await client.send(body, dedup_key=dedup_key, ttl_seconds=ttl)
    except Exception as e:
        # 最外层兜底 — 绝不影响 Agent 主流程
        log.error("dingtalk_notify_event_failed", event=event_type, error=str(e))
