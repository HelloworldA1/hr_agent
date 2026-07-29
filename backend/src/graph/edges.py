from langgraph.graph import END

from src.graph.state import CandidateState


def route_by_status(state: CandidateState) -> str:
    """入口路由：根据 DB status 决定走哪个 node"""
    status = state.get("status")

    if status == "resume_unrequest":
        return "send_request"
    elif status == "waiting_for_resume":
        return "check_resume"
    elif status in ("resume_detected", "resume_downloaded"):
        return "download_resume"
    elif status == "approved":
        return "send_interview_invite"
    elif status == "rejected":
        return "send_rejection"
    else:
        return END


def route_after_check_resume(state: CandidateState) -> str:
    """check_resume 后：下载完成 → parse，其他 → 结束"""
    if state.get("status") == "resume_downloaded":
        return "parse_and_score"
    return END


def route_after_parse_and_score(state: CandidateState) -> str:
    """parse_and_score 后根据推荐等级 + 岗位配置四路分发"""
    recommendation = state.get("recommendation", "D")
    auto_reject = state.get("auto_reject_low_score", True)
    auto_schedule = state.get("auto_schedule_interview", False)

    if recommendation in ("C", "D"):
        if auto_reject:
            return "click_not_suitable"
        return "wait_approval"

    # A/B
    if auto_schedule:
        return "send_schedule_options"
    return "wait_approval"
