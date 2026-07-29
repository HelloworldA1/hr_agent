import os
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel


class WorkingHoursConfig(BaseModel):
    start: str
    end: str
    timezone: str


class AgentConfig(BaseModel):
    polling_interval_seconds: int = 1800
    working_hours: WorkingHoursConfig


class BrowserConfig(BaseModel):
    chrome_path: str = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    profile_dir: str = "~/.hr_agent/chrome_profile"
    cdp_port: int = 9222
    boss_chat_url: str = "https://www.zhipin.com/web/geek/chat"


class LLMConfig(BaseModel):
    model: str = "claude-sonnet-4-20250514"
    vision_model: str = "claude-sonnet-4-20250514"
    temperature: float = 0.1
    max_retries: int = 3
    # 【新增 · 2026-07-20】未读列表专用视觉模型（Kimi K2.6），仅 scan_page_llm 使用
    # scan_llm_enabled=False 时走 OCR 老路径，与开关前完全一致
    scan_llm_model: str = "kimi-k2.6"
    scan_llm_enabled: bool = False


class ButtonPosition(BaseModel):
    img_x: int
    img_y: int


class ButtonPositionsConfig(BaseModel):
    all_button: ButtonPosition
    unread_button: ButtonPosition


class InputBoxConfig(BaseModel):
    img_x: int
    img_y: int


class RefreshRegionConfig(BaseModel):
    x_min: int = 1026
    y_min: int = 370
    x_max: int = 1880
    y_max: int = 912


class RefreshMenuOffsetConfig(BaseModel):
    dx: int = 60
    dy: int = 185


class ScreenConfig(BaseModel):
    retina_scale: int = 2
    boss_app_name: str = "BOSS直聘"
    capture_format: str = "png"
    button_positions: Optional[ButtonPositionsConfig] = None
    input_box: Optional[InputBoxConfig] = None
    not_suitable_button: Optional[ButtonPosition] = None
    interview_button: Optional[ButtonPosition] = None
    # 【新增 · 2026-07-20】面试卡片顶部单选按钮坐标
    interview_mode_offline_radio: Optional[ButtonPosition] = None
    interview_mode_online_radio: Optional[ButtonPosition] = None
    recommend_tab: Optional[ButtonPosition] = None
    recommend_position_filter: Optional[ButtonPosition] = None
    messages_tab: Optional[ButtonPosition] = None
    close_popup: Optional[ButtonPosition] = None
    refresh_region: Optional[RefreshRegionConfig] = None
    refresh_menu_offset: Optional[RefreshMenuOffsetConfig] = None


class InteractionConfig(BaseModel):
    typing_speed_cpm: int = 200
    mouse_speed: str = "normal"
    click_delay_range: list[float] = [0.1, 0.3]
    send_delay_range: list[float] = [1.0, 3.0]


class DatabaseConfig(BaseModel):
    host: str = "localhost"
    port: int = 3306
    user: str = "root"
    password: str = ""
    database: str = "hr_agent"


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


class PersistenceConfig(BaseModel):
    screenshots_dir: str = "./data/screenshots"
    resumes_dir: str = "./data/resumes"
    reports_dir: str = "./data/reports"
    chats_dir: str = "./data/chats"


class PacingConfig(BaseModel):
    batch_size: int = 5
    batch_rest_min: int = 60
    batch_rest_max: int = 120
    candidate_delay_min: int = 5
    candidate_delay_max: int = 15
    chat_view_delay_min: int = 2
    chat_view_delay_max: int = 5
    type_delay_min: int = 1
    type_delay_max: int = 3
    schedule_poll_interval_min: int = 30
    schedule_poll_interval_max: int = 45
    schedule_poll_rounds: int = 4
    schedule_timeout_minutes: int = 999999  # 极大值 = 事实上禁用超时催促
    schedule_max_reminders: int = 2


class DingTalkEventsConfig(BaseModel):
    risk_control: bool = True
    interview_confirmed: bool = True
    agent_error: bool = True
    agent_lifecycle: bool = False
    daily_summary: bool = True
    warning_interview_card_failed: bool = True
    warning_no_available_slot: bool = True
    warning_vip_insufficient: bool = True
    warning_boss_window_missing: bool = True
    # 【临时改动 · 2026-07-17】候选人确认时间 → 人工发面试卡片
    warning_candidate_confirmed_manual: bool = True


class DingTalkMentionsConfig(BaseModel):
    interview_confirmed: list[str] = []
    interview_card_failed: list[str] = []
    no_available_slot: list[str] = []
    agent_error: list[str] = []


class DingTalkConfig(BaseModel):
    enabled: bool = False
    events: DingTalkEventsConfig = DingTalkEventsConfig()
    mentions: DingTalkMentionsConfig = DingTalkMentionsConfig()
    daily_summary_time: str = "18:00"


class AppConfig(BaseModel):
    platform: str = "macos"  # "macos" | "windows"
    agent: AgentConfig
    browser: BrowserConfig
    llm: LLMConfig
    screen: ScreenConfig
    interaction: InteractionConfig
    database: DatabaseConfig
    server: ServerConfig
    persistence: PersistenceConfig
    pacing: PacingConfig = PacingConfig()
    dingtalk: DingTalkConfig = DingTalkConfig()


_config: Optional[AppConfig] = None


def load_config(config_path: str = None) -> AppConfig:
    global _config
    if _config is not None:
        return _config

    if config_path is None:
        config_path = Path(__file__).parent.parent.parent / "config" / "settings.yaml"

    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    _config = AppConfig(**raw)

    db_password = os.getenv("DB_PASSWORD")
    if db_password:
        _config.database.password = db_password

    return _config


def reload_config() -> AppConfig:
    global _config
    _config = None
    return load_config()


def load_reply_template(template_name: str, **kwargs) -> str:
    templates_dir = Path(__file__).parent.parent.parent / "config" / "reply_templates"
    template_path = templates_dir / f"{template_name}.txt"

    with open(template_path, "r", encoding="utf-8") as f:
        template = f.read().strip()

    return template.format(**kwargs)
