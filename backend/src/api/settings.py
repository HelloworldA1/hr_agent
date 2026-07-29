import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

import aiomysql
import httpx
import yaml
from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.db.crud import get_setting, set_setting
from src.db.database import get_pool
from src.utils.config_loader import load_config, reload_config

router = APIRouter(prefix="/api/settings", tags=["settings"])

_BACKEND_DIR = Path(__file__).parent.parent.parent
_ENV_PATH = _BACKEND_DIR / ".env"
_YAML_PATH = _BACKEND_DIR / "config" / "settings.yaml"


# --- 平台配置 ---

class PlatformRequest(BaseModel):
    platform: str  # "macos" | "windows"


@router.get("/platform")
async def get_platform():
    cfg = load_config()
    return {"platform": cfg.platform}


@router.put("/platform")
async def set_platform(body: PlatformRequest):
    if body.platform not in ("macos", "windows"):
        return {"ok": False, "error": "platform must be 'macos' or 'windows'"}

    with open(_YAML_PATH, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    raw["platform"] = body.platform

    with open(_YAML_PATH, "w", encoding="utf-8") as f:
        yaml.dump(raw, f, default_flow_style=False, allow_unicode=True)

    reload_config()
    return {"ok": True, "platform": body.platform}


def _mask(value: str, prefix: int = 4, suffix: int = 4) -> str:
    if not value or len(value) <= prefix + suffix:
        return "****"
    return value[:prefix] + "***" + value[-suffix:]


def _read_env() -> dict[str, str]:
    env = {}
    if _ENV_PATH.exists():
        for line in _ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def _write_env(updates: dict[str, str]) -> None:
    env = _read_env()
    env.update(updates)
    lines = [f"{k}={v}" for k, v in env.items()]
    _ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


class UpdateRecommendRequest(BaseModel):
    enabled: bool


@router.get("/recommend_enabled")
async def get_recommend_enabled():
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            val = await get_setting(cur, "recommend_enabled")
            return {"recommend_enabled": val == "1"}


@router.put("/recommend_enabled")
async def set_recommend_enabled(body: UpdateRecommendRequest):
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await set_setting(cur, "recommend_enabled", "1" if body.enabled else "0")
            await conn.commit()
    return {"recommend_enabled": body.enabled}


# --- 系统配置读写 ---

class DatabaseConfigRequest(BaseModel):
    host: str
    port: int
    user: str
    password: str
    database: str


class UpdateConfigRequest(BaseModel):
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    database: Optional[DatabaseConfigRequest] = None


@router.get("/config")
async def get_config():
    env = _read_env()
    cfg = load_config()

    return {
        "llm_api_key": _mask(env.get("LLM_API_KEY", "")),
        "llm_base_url": env.get("LLM_BASE_URL", ""),
        "database": {
            "host": cfg.database.host,
            "port": cfg.database.port,
            "user": cfg.database.user,
            "password": _mask(env.get("DB_PASSWORD", cfg.database.password)),
            "database": cfg.database.database,
        },
    }


@router.put("/config")
async def update_config(body: UpdateConfigRequest):
    env_updates = {}

    if body.llm_api_key and "***" not in body.llm_api_key:
        env_updates["LLM_API_KEY"] = body.llm_api_key

    if body.llm_base_url is not None:
        env_updates["LLM_BASE_URL"] = body.llm_base_url

    if body.database:
        with open(_YAML_PATH, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)

        raw["database"]["host"] = body.database.host
        raw["database"]["port"] = body.database.port
        raw["database"]["user"] = body.database.user
        raw["database"]["database"] = body.database.database

        if body.database.password and "***" not in body.database.password:
            env_updates["DB_PASSWORD"] = body.database.password
            raw["database"]["password"] = ""

        with open(_YAML_PATH, "w", encoding="utf-8") as f:
            yaml.dump(raw, f, default_flow_style=False, allow_unicode=True)

    if env_updates:
        _write_env(env_updates)

    reload_config()
    return {"ok": True}


# --- LLM 模型列表 + 选择 ---

@router.get("/models")
async def get_models():
    """从 LLM API 获取可用模型列表"""
    env = _read_env()
    api_key = env.get("LLM_API_KEY", "")
    base_url = env.get("LLM_BASE_URL", "")

    if not api_key or not base_url:
        return {"models": [], "error": "未配置 LLM API Key 或 Base URL"}

    url = base_url.rstrip("/") + "/models"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {api_key}"})
            resp.raise_for_status()
            data = resp.json()

        models = []
        for m in data.get("data", []):
            models.append(m.get("id", ""))
        models = sorted([m for m in models if m])
        return {"models": models}
    except Exception as e:
        return {"models": [], "error": str(e)}


@router.get("/model")
async def get_model():
    """获取当前选择的模型"""
    cfg = load_config()
    return {
        "model": cfg.llm.model,
        "vision_model": cfg.llm.vision_model,
        "scan_llm_model": cfg.llm.scan_llm_model,
        "scan_llm_enabled": cfg.llm.scan_llm_enabled,
    }


class UpdateModelRequest(BaseModel):
    model: Optional[str] = None
    vision_model: Optional[str] = None
    scan_llm_model: Optional[str] = None
    scan_llm_enabled: Optional[bool] = None


@router.put("/model")
async def update_model(body: UpdateModelRequest):
    """更新模型配置"""
    with open(_YAML_PATH, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    llm = raw.setdefault("llm", {})
    if body.model:
        llm["model"] = body.model
    if body.vision_model:
        llm["vision_model"] = body.vision_model
    if body.scan_llm_model is not None:
        llm["scan_llm_model"] = body.scan_llm_model
    if body.scan_llm_enabled is not None:
        llm["scan_llm_enabled"] = body.scan_llm_enabled

    with open(_YAML_PATH, "w", encoding="utf-8") as f:
        yaml.dump(raw, f, default_flow_style=False, allow_unicode=True)

    reload_config()
    return {"ok": True, "model": llm.get("model"), "vision_model": llm.get("vision_model"),
            "scan_llm_model": llm.get("scan_llm_model"), "scan_llm_enabled": llm.get("scan_llm_enabled")}


# --- 屏幕坐标点位配置 ---

class PointRequest(BaseModel):
    img_x: int
    img_y: int


class RefreshRegionRequest(BaseModel):
    x_min: int
    y_min: int
    x_max: int
    y_max: int


class RefreshMenuOffsetRequest(BaseModel):
    dx: int
    dy: int


class ScreenPointsRequest(BaseModel):
    retina_scale: Optional[int] = None
    all_button: Optional[PointRequest] = None
    unread_button: Optional[PointRequest] = None
    input_box: Optional[PointRequest] = None
    not_suitable_button: Optional[PointRequest] = None
    interview_button: Optional[PointRequest] = None
    interview_mode_offline_radio: Optional[PointRequest] = None
    interview_mode_online_radio: Optional[PointRequest] = None
    recommend_tab: Optional[PointRequest] = None
    recommend_position_filter: Optional[PointRequest] = None
    messages_tab: Optional[PointRequest] = None
    close_popup: Optional[PointRequest] = None
    refresh_region: Optional[RefreshRegionRequest] = None
    refresh_menu_offset: Optional[RefreshMenuOffsetRequest] = None


def _point_dict(obj) -> dict | None:
    if obj is None:
        return None
    return {"img_x": obj.img_x, "img_y": obj.img_y}


@router.get("/screen_points")
async def get_screen_points():
    cfg = load_config().screen
    return {
        "retina_scale": cfg.retina_scale,
        "all_button": _point_dict(cfg.button_positions.all_button) if cfg.button_positions else None,
        "unread_button": _point_dict(cfg.button_positions.unread_button) if cfg.button_positions else None,
        "input_box": _point_dict(cfg.input_box),
        "not_suitable_button": _point_dict(cfg.not_suitable_button),
        "interview_button": _point_dict(cfg.interview_button),
        "interview_mode_offline_radio": _point_dict(cfg.interview_mode_offline_radio),
        "interview_mode_online_radio": _point_dict(cfg.interview_mode_online_radio),
        "recommend_tab": _point_dict(cfg.recommend_tab),
        "recommend_position_filter": _point_dict(cfg.recommend_position_filter),
        "messages_tab": _point_dict(cfg.messages_tab),
        "close_popup": _point_dict(cfg.close_popup),
        "refresh_region": {
            "x_min": cfg.refresh_region.x_min,
            "y_min": cfg.refresh_region.y_min,
            "x_max": cfg.refresh_region.x_max,
            "y_max": cfg.refresh_region.y_max,
        } if cfg.refresh_region else None,
        "refresh_menu_offset": {
            "dx": cfg.refresh_menu_offset.dx,
            "dy": cfg.refresh_menu_offset.dy,
        } if cfg.refresh_menu_offset else None,
    }


@router.put("/screen_points")
async def update_screen_points(body: ScreenPointsRequest):
    with open(_YAML_PATH, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    screen = raw.setdefault("screen", {})

    if body.retina_scale is not None:
        screen["retina_scale"] = body.retina_scale

    if body.all_button or body.unread_button:
        bp = screen.setdefault("button_positions", {})
        if body.all_button:
            bp["all_button"] = body.all_button.model_dump()
        if body.unread_button:
            bp["unread_button"] = body.unread_button.model_dump()

    for field in ["input_box", "not_suitable_button", "interview_button",
                  "interview_mode_offline_radio", "interview_mode_online_radio",
                  "recommend_tab", "recommend_position_filter", "messages_tab", "close_popup"]:
        val = getattr(body, field)
        if val is not None:
            screen[field] = val.model_dump()

    if body.refresh_region:
        screen["refresh_region"] = body.refresh_region.model_dump()
    if body.refresh_menu_offset:
        screen["refresh_menu_offset"] = body.refresh_menu_offset.model_dump()

    with open(_YAML_PATH, "w", encoding="utf-8") as f:
        yaml.dump(raw, f, default_flow_style=False, allow_unicode=True)

    reload_config()
    return {"ok": True}


# --- 启动 mouse_tracker ---

_tracker_proc: subprocess.Popen | None = None


@router.post("/launch_mouse_tracker")
async def launch_mouse_tracker():
    global _tracker_proc
    if _tracker_proc and _tracker_proc.poll() is None:
        return {"ok": True, "message": "already_running", "pid": _tracker_proc.pid}

    script = _BACKEND_DIR / "tools" / "mouse_tracker.py"
    _tracker_proc = subprocess.Popen(
        [sys.executable, str(script)],
        cwd=str(_BACKEND_DIR),
    )
    return {"ok": True, "pid": _tracker_proc.pid}


# --- 启动坐标验证 ---

_verify_proc: subprocess.Popen | None = None


@router.post("/launch_coord_verify")
async def launch_coord_verify():
    global _verify_proc
    if _verify_proc and _verify_proc.poll() is None:
        return {"ok": True, "message": "already_running", "pid": _verify_proc.pid}

    script = _BACKEND_DIR / "tools" / "coord_verify.py"
    _verify_proc = subprocess.Popen(
        [sys.executable, str(script)],
        cwd=str(_BACKEND_DIR),
    )
    return {"ok": True, "pid": _verify_proc.pid}


# --- 点位示意图 ---

@router.get("/screen_example/{filename}")
async def get_screen_example(filename: str):
    allowed = {"set_example_1.png", "set_example_2.png"}
    if filename not in allowed:
        return {"error": "not found"}
    path = _BACKEND_DIR / "data" / "screenshots" / filename
    return FileResponse(path, media_type="image/png")
