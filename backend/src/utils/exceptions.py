class RiskControlDetected(Exception):
    """BOSS 直聘触发风控验证页面"""
    pass


class InterviewCardFailure(Exception):
    """面试卡片发送失败，触发熔断策略 X：Agent 立即停机等待人工介入。"""

    def __init__(self, candidate_name: str, position: str, slot: tuple | None, reason: str):
        self.candidate_name = candidate_name
        self.position = position
        self.slot = slot  # (date, start, end) 或 None（超时时可能没走到确定时间）
        self.reason = reason
        super().__init__(f"面试卡片发送失败: {candidate_name} ({reason})")
