"""
测试脚本：OCR 扫描未读列表识别效果
使用方法：
1. 运行：python tools/test_ocr_scan.py
2. 脚本会自动切到 BOSS 直聘窗口截图并识别
3. 也可传入截图路径：python tools/test_ocr_scan.py path/to/screenshot.png
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")


async def main():
    from src.perception.ocr import ocr_screenshot_with_boxes
    from src.perception.capture import DesktopCapture
    from PIL import Image

    if len(sys.argv) > 1:
        screenshot_path = sys.argv[1]
    else:
        # 切到 BOSS 窗口并截图
        cap = DesktopCapture()
        window = cap.find_window()
        if not window:
            print("未找到 BOSS 直聘窗口")
            return
        cap.activate_window()
        await asyncio.sleep(1.0)
        screenshot_path = cap.screenshot("detect")
        print(f"已截图: {screenshot_path}\n")

    print(f"=== OCR 扫描测试 ===")
    print(f"截图: {screenshot_path}\n")

    img = Image.open(screenshot_path)
    img_width = img.width
    list_x_max = int(img_width * 0.35)
    print(f"图片尺寸: {img.width}x{img.height}")
    print(f"左侧列表区域: x < {list_x_max}\n")

    print("--- 全部 OCR 结果（左侧列表区域）---")
    items = ocr_screenshot_with_boxes(screenshot_path)
    for item in items:
        if item["center_x"] < list_x_max:
            print(f"  [{item['center_x']:4d}, {item['center_y']:4d}] \"{item['text']}\"  conf={item['confidence']:.3f}")

    print(f"\n--- 提取的候选人 ---")
    candidates = []
    for item in items:
        text = item["text"].strip()
        cx = item["center_x"]

        if cx > list_x_max:
            continue

        if "没有更多" in text:
            print(f"  [到底标记] {text}")
            continue

        parts = text.split()
        if len(parts) >= 2:
            name = parts[0]
            position = " ".join(parts[1:])
            if len(name) >= 2 and len(position) >= 2:
                candidates.append(f"{name}_{position}")
                print(f"  ✓ {name}_{position}")

    print(f"\n共识别 {len(candidates)} 位候选人")


if __name__ == "__main__":
    asyncio.run(main())
