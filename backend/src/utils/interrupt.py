import json
import os
from datetime import datetime
from pathlib import Path

from src.utils.logger import get_logger

log = get_logger("utils.interrupt")

_RECORD_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data", "interrupt_record.json"
)


def save_interrupt_record(
    reason: str,
    current_candidate: dict | None = None,
    pending_candidates: list[str] | None = None,
    misclicked_candidates: list[str] | None = None,
):
    """保存中断记录到 JSON 文件"""
    record = {
        "interrupted_at": datetime.now().isoformat(),
        "reason": reason,
        "current_candidate": current_candidate,
        "pending_candidates": pending_candidates or [],
        "misclicked_candidates": misclicked_candidates or [],
    }

    Path(os.path.dirname(_RECORD_PATH)).mkdir(parents=True, exist_ok=True)
    with open(_RECORD_PATH, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    log.info("interrupt_record_saved", reason=reason, path=_RECORD_PATH)


def load_interrupt_record() -> dict | None:
    """读取中断记录，不存在则返回 None"""
    if not os.path.exists(_RECORD_PATH):
        return None
    try:
        with open(_RECORD_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        log.warning("interrupt_record_load_failed", error=str(e))
        return None


def clear_interrupt_record():
    """清除中断记录文件"""
    if os.path.exists(_RECORD_PATH):
        os.remove(_RECORD_PATH)
        log.info("interrupt_record_cleared")
