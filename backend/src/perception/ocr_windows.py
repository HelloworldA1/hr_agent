"""
Windows OCR 实现 — 使用 PaddleOCR
"""
import tempfile
from pathlib import Path

from src.utils.logger import get_logger

log = get_logger("perception.ocr_windows")

_ocr_instance = None


def _get_ocr():
    """懒加载 PaddleOCR 实例（首次调用约需 2-3 秒）"""
    global _ocr_instance
    if _ocr_instance is None:
        import logging
        logging.getLogger("ppocr").setLevel(logging.WARNING)
        from paddleocr import PaddleOCR
        _ocr_instance = PaddleOCR(use_angle_cls=True, lang="ch")
    return _ocr_instance


def ocr_image_windows(image_path: str) -> str:
    """使用 PaddleOCR 对图片执行 OCR，返回全部文本"""
    ocr = _get_ocr()
    try:
        result = ocr.ocr(image_path, cls=True)
    except Exception as e:
        log.warning("ocr_failed", error=str(e))
        return ""

    if not result or not result[0]:
        return ""

    texts = []
    for line in result[0]:
        if line and len(line) >= 2:
            texts.append(line[1][0])
    return "\n".join(texts)


def ocr_with_boxes(image_path: str) -> list[dict]:
    """
    使用 PaddleOCR 对图片执行 OCR，返回每个文字块的内容、位置和置信度。
    返回: [{"text": "刘扬", "box": [[x1,y1],[x2,y2],[x3,y3],[x4,y4]], "center_x": cx, "center_y": cy, "confidence": 0.98}, ...]
    """
    ocr = _get_ocr()
    try:
        result = ocr.ocr(image_path, cls=True)
    except Exception as e:
        log.warning("ocr_with_boxes_failed", error=str(e))
        return []

    if not result or not result[0]:
        return []

    items = []
    for line in result[0]:
        if line and len(line) >= 2:
            box = line[0]
            text = line[1][0]
            confidence = line[1][1]
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            items.append({
                "text": text,
                "box": box,
                "center_x": int(sum(xs) / 4),
                "center_y": int(sum(ys) / 4),
                "confidence": confidence,
            })
    return items


def ocr_pixmap_windows(pix) -> str:
    """对 PyMuPDF pixmap 使用 PaddleOCR"""
    tmp_path = Path(tempfile.gettempdir()) / "hr_agent_ocr_tmp.png"
    img_data = pix.tobytes("png")
    tmp_path.write_bytes(img_data)

    result = ocr_image_windows(str(tmp_path))

    try:
        tmp_path.unlink()
    except Exception:
        pass

    return result
