from typing_extensions import TypedDict


class CandidateState(TypedDict, total=False):
    # 标识
    candidate_id: str
    boss_chat_name: str
    position_name: str

    # 状态（由 DB 驱动，入口路由依据）
    status: str

    # 简历相关（图执行过程中填充）
    has_resume: bool
    resume_path: str
    resume_data: dict
    match_score: float
    recommendation: str

    # 岗位配置（parse_and_score 填充，供路由使用）
    auto_reject_low_score: bool
    auto_schedule_interview: bool

    # 审批（HR 触发 send_invite/send_rejection 时传入）
    approval_decision: str

    # defer 标记（rank > 7，外层放回 pending）
    defer: bool

    # 跳过导航（由外层已通过全部列表打开对话时设置）
    skip_navigation: bool

    # 误点候选人名（click_candidate mismatch 时带出）
    misclicked_name: str

    # 异常
    error: str
