import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.utils.logger import get_logger

log = get_logger("api.ws")

router = APIRouter(tags=["websocket"])

_connections: list[WebSocket] = []
LOG_FILE = Path("data/logs/agent_logs.jsonl")
MAX_LOGS = 500


async def broadcast_log(level: str, message: str, data: dict = None):
    entry = {
        "time": datetime.now().isoformat(),
        "level": level,
        "message": message,
    }
    if data:
        entry["data"] = data

    _append_to_file(entry)

    for ws in _connections[:]:
        try:
            await ws.send_json({"type": "log", "payload": entry})
        except Exception:
            if ws in _connections:
                _connections.remove(ws)


def _append_to_file(entry: dict):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _truncate_if_needed():
    if not LOG_FILE.exists():
        return
    lines = LOG_FILE.read_text(encoding="utf-8").strip().split("\n")
    if len(lines) > MAX_LOGS:
        keep = lines[-MAX_LOGS:]
        LOG_FILE.write_text("\n".join(keep) + "\n", encoding="utf-8")


@router.websocket("/api/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _connections.append(ws)
    log.info("ws_connected", total=len(_connections))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        if ws in _connections:
            _connections.remove(ws)
        log.info("ws_disconnected", total=len(_connections))


@router.get("/api/logs")
async def get_logs(limit: int = 200):
    if not LOG_FILE.exists():
        return {"logs": []}
    lines = LOG_FILE.read_text(encoding="utf-8").strip().split("\n")
    logs = []
    for line in lines[-limit:]:
        if line.strip():
            try:
                logs.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return {"logs": logs}


@router.delete("/api/logs")
async def clear_logs():
    if LOG_FILE.exists():
        LOG_FILE.unlink()
    return {"status": "cleared"}
