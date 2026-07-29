import json
import re

import fitz

from src.llm.client import LLMClient
from src.llm.prompts import PARSE_RESUME_PROMPT
from src.perception.ocr import ocr_pixmap
from src.utils.logger import get_logger

log = get_logger("resume.parser")


def _is_valid_text(text: str) -> bool:
    """检测提取的文本是否为有效内容（非字体加密乱码）"""
    if not text or len(text) < 50:
        return False
    chinese_chars = len(re.findall(r"[一-鿿]", text))
    return chinese_chars / len(text) > 0.1


def extract_text(pdf_path: str) -> str:
    """从 PDF 文件中提取文本，优先直接提取文本层，失败或乱码再 OCR"""
    doc = fitz.open(pdf_path)
    pages_text = []

    for page in doc:
        text = page.get_text().strip()
        if _is_valid_text(text):
            pages_text.append(text)
        else:
            pix = page.get_pixmap(dpi=200)
            ocr_text = _ocr_pixmap(pix)
            if ocr_text.strip():
                pages_text.append(ocr_text)

    doc.close()
    full_text = "\n".join(pages_text)
    log.info("extract_text_done", path=pdf_path, chars=len(full_text))
    return full_text


def _ocr_pixmap(pix) -> str:
    """对单页渲染图执行 OCR 识别文字（跨平台分发）"""
    return ocr_pixmap(pix)


def parse_resume(resume_text: str, llm: LLMClient) -> dict:
    """用 LLM 将简历文本结构化为 JSON，解析失败自动重试一次"""
    prompt = PARSE_RESUME_PROMPT.format(resume_text=resume_text)
    for attempt in range(2):
        raw = llm.chat(prompt)
        log.info("parse_resume_response", response=raw[:200], attempt=attempt + 1)
        try:
            return _parse_json(raw)
        except (json.JSONDecodeError, ValueError) as e:
            if attempt == 0:
                log.warning("parse_resume_json_retry", error=str(e))
            else:
                raise


def _parse_json(text: str) -> dict:
    """从 LLM 输出中提取 JSON（使用 json_repair 容错解析）"""
    import re
    import json_repair
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if match:
        cleaned = match.group(1).strip()
    return json_repair.loads(cleaned)
