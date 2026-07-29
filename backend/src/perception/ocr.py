"""
OCR 模块 — 统一使用 PaddleOCR（全平台）。

对外暴露:
  - ocr_screenshot(image_path: str) -> str  — 对截图执行 OCR
  - ocr_pixmap(pix) -> str                  — 对 PyMuPDF pixmap 执行 OCR
  - ocr_screenshot_with_boxes(image_path: str) -> list[dict]  — OCR 并返回文字+坐标
"""
from src.perception.ocr_windows import ocr_image_windows, ocr_with_boxes, ocr_pixmap_windows


def ocr_screenshot(image_path: str) -> str:
    """对截图执行 OCR，返回全部文本"""
    return ocr_image_windows(image_path)


def ocr_screenshot_with_boxes(image_path: str) -> list[dict]:
    """对截图执行 OCR，返回每个文字块的内容和位置坐标"""
    return ocr_with_boxes(image_path)


def ocr_pixmap(pix) -> str:
    """对 PyMuPDF 渲染的 pixmap 执行 OCR"""
    return ocr_pixmap_windows(pix)
