from langgraph.graph import StateGraph, START, END

from src.graph.state import CandidateState
from src.graph.nodes import (
    send_request,
    check_resume,
    download_resume,
    parse_and_score,
    wait_approval,
    send_interview_invite,
    send_rejection,
    click_not_suitable,
    send_schedule_options,
)
from src.graph.edges import route_by_status, route_after_check_resume, route_after_parse_and_score


def build_graph():
    graph = StateGraph(CandidateState)

    graph.add_node("send_request", send_request)
    graph.add_node("check_resume", check_resume)
    graph.add_node("download_resume", download_resume)
    graph.add_node("parse_and_score", parse_and_score)
    graph.add_node("wait_approval", wait_approval)
    graph.add_node("send_interview_invite", send_interview_invite)
    graph.add_node("send_rejection", send_rejection)
    graph.add_node("click_not_suitable", click_not_suitable)
    graph.add_node("send_schedule_options", send_schedule_options)

    # 入口：根据 status 路由到对应 node
    graph.add_conditional_edges(START, route_by_status, {
        "send_request": "send_request",
        "check_resume": "check_resume",
        "download_resume": "download_resume",
        "send_interview_invite": "send_interview_invite",
        "send_rejection": "send_rejection",
        END: END,
    })

    # send_request → END
    graph.add_edge("send_request", END)

    # check_resume → 条件：下载完成走 parse，其他结束
    graph.add_conditional_edges("check_resume", route_after_check_resume, {
        "parse_and_score": "parse_and_score",
        END: END,
    })

    # download → parse
    graph.add_edge("download_resume", "parse_and_score")

    # parse_and_score → 条件路由（四路分发）
    graph.add_conditional_edges("parse_and_score", route_after_parse_and_score, {
        "click_not_suitable": "click_not_suitable",
        "wait_approval": "wait_approval",
        "send_schedule_options": "send_schedule_options",
    })

    # 终端节点 → END
    graph.add_edge("wait_approval", END)
    graph.add_edge("click_not_suitable", END)
    graph.add_edge("send_schedule_options", END)

    # 审批后直接进入的 node → END
    graph.add_edge("send_interview_invite", END)
    graph.add_edge("send_rejection", END)

    return graph.compile()
