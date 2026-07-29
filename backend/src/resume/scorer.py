import json
import os
from pathlib import Path

from src.llm.client import LLMClient
from src.llm.prompts import SCORE_RESUME_PROMPT
from src.utils.logger import get_logger

log = get_logger("resume.scorer")

RECOMMENDATION_MAP = {
    "A": "比较推荐",
    "B": "推荐",
    "C": "一般",
    "D": "不推荐",
}


def score_resume(resume_data: dict, jd: dict, llm: LLMClient) -> dict:
    """用 LLM 逐条对照 JD 要求对简历打分，JSON 解析失败自动重试一次"""
    required_skills = jd.get("required_skills") or []
    preferred_skills = jd.get("preferred_skills") or []

    required_text = "\n".join(f"- {s}" for s in required_skills) if required_skills else "无"
    preferred_text = "\n".join(f"- {s}" for s in preferred_skills) if preferred_skills else "无"

    prompt = SCORE_RESUME_PROMPT.format(
        resume_json=json.dumps(resume_data, ensure_ascii=False, indent=2),
        position_name=jd.get("title", ""),
        education_req=jd.get("education_req", "不限"),
        description=jd.get("description", ""),
        required_skills=required_text,
        preferred_skills=preferred_text,
    )

    for attempt in range(3):
        raw = llm.chat(prompt)
        log.info("score_resume_response", response=raw[:200], attempt=attempt + 1)
        try:
            return _parse_json(raw)
        except (json.JSONDecodeError, ValueError) as e:
            if attempt < 2:
                log.warning("score_resume_json_retry", error=str(e))
            else:
                raise


def generate_report(score_result: dict, resume_data: dict, position_name: str, candidate_id: str) -> str:
    """根据打分结果生成 Markdown 评估报告，返回文件路径"""
    name = resume_data.get("name") or "未知"
    education = resume_data.get("education") or ""
    school = resume_data.get("school") or ""
    graduation_year = resume_data.get("graduation_year") or ""

    recommendation = score_result.get("recommendation", "")
    rec_cn = RECOMMENDATION_MAP.get(recommendation, recommendation)
    total_score = score_result.get("total_score", 0)
    summary = score_result.get("summary", "")

    lines = [
        "# 简历评估报告",
        "",
        "## 候选人信息",
        f"- 姓名：{name}",
        f"- 学历：{school} {education} {graduation_year}届" if graduation_year else f"- 学历：{school} {education}",
        f"- 应聘岗位：{position_name}",
        "",
        "## 岗位匹配评分",
        "",
    ]

    # 学历匹配
    edu_match = score_result.get("education_match")
    if edu_match:
        lines.append("### 学历要求")
        lines.append("")
        lines.append("| 要求 | 得分 | 依据 |")
        lines.append("|------|------|------|")
        lines.append(f"| {edu_match['requirement']} | {edu_match['score']}/10 | {edu_match['evidence']} |")
        lines.append("")

    # 必要条件
    required_items = score_result.get("required_items", [])
    if required_items:
        lines.append("### 必要条件")
        lines.append("")
        lines.append("| 要求 | 得分 | 依据 |")
        lines.append("|------|------|------|")
        for item in required_items:
            req = item.get("requirement", "")
            score = item.get("score", 0)
            evidence = item.get("evidence", "")
            lines.append(f"| {req} | {score}/10 | {evidence} |")
        lines.append("")

    # 加分项
    preferred_items = score_result.get("preferred_items", [])
    if preferred_items:
        lines.append("### 加分项")
        lines.append("")
        lines.append("| 要求 | 得分 | 依据 |")
        lines.append("|------|------|------|")
        for item in preferred_items:
            req = item.get("requirement", "")
            score = item.get("score", 0)
            evidence = item.get("evidence", "")
            lines.append(f"| {req} | {score}/10 | {evidence} |")
        lines.append("")

    # 综合评价
    lines.append("## 综合评价")
    lines.append("")
    lines.append(f"总分：{total_score} / 100")
    lines.append(f"推荐等级：{recommendation}（{rec_cn}）")
    lines.append("")
    lines.append(summary)

    content = "\n".join(lines)

    # 写入文件
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    reports_dir = os.path.join(base_dir, "data", "reports")
    Path(reports_dir).mkdir(parents=True, exist_ok=True)
    report_path = os.path.join(reports_dir, f"{candidate_id}.md")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(content)

    log.info("generate_report_done", path=report_path)
    return report_path


def _parse_json(text: str) -> dict:
    """从 LLM 输出中提取 JSON (使用 json_repair 容错解析)"""
    import re
    import json_repair
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if match:
        cleaned = match.group(1).strip()
    return json_repair.loads(cleaned)



