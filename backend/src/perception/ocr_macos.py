"""
macOS OCR 实现 — 使用 Vision Framework
"""
from src.utils.logger import get_logger

log = get_logger("perception.ocr_macos")


def ocr_image_macos(image_path: str) -> str:
    """使用 macOS Vision Framework 对图片执行 OCR"""
    import Quartz
    import Vision
    from Foundation import NSData

    with open(image_path, "rb") as f:
        img_data = f.read()

    ns_data = NSData.dataWithBytes_length_(img_data, len(img_data))
    ci_image = Quartz.CIImage.imageWithData_(ns_data)
    handler = Vision.VNImageRequestHandler.alloc().initWithCIImage_options_(ci_image, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLanguages_(["zh-Hans", "en"])
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelFast)

    success, error = handler.performRequests_error_([request], None)
    if not success:
        log.warning("ocr_failed", error=str(error))
        return ""

    texts = []
    for obs in request.results():
        candidate = obs.topCandidates_(1)
        if candidate:
            texts.append(candidate[0].string())
    return "\n".join(texts)


def ocr_pixmap_macos(pix) -> str:
    """对 PyMuPDF pixmap 使用 macOS Vision OCR"""
    import Quartz
    import Vision
    from Foundation import NSData

    img_data = pix.tobytes("png")
    ns_data = NSData.dataWithBytes_length_(img_data, len(img_data))
    ci_image = Quartz.CIImage.imageWithData_(ns_data)

    handler = Vision.VNImageRequestHandler.alloc().initWithCIImage_options_(ci_image, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLanguages_(["zh-Hans", "en"])
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)

    success, error = handler.performRequests_error_([request], None)
    if not success:
        log.warning("ocr_failed", error=str(error))
        return ""

    texts = []
    for obs in request.results():
        candidate = obs.topCandidates_(1)
        if candidate:
            texts.append(candidate[0].string())
    return "\n".join(texts)
