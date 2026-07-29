"""
测试脚本：OCR 定位"全部"和"未读"按钮坐标
使用方法：
1. 打开 BOSS 直聘
2. 运行：python tools/test_locate_buttons.py
3. 输出所有"全部"和"未读"文字的 OCR 坐标及转换后的屏幕坐标
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")


async def main():
    from src.perception.capture import DesktopCapture
    from src.perception.ocr import ocr_screenshot_with_boxes

    print("=== OCR 定位「全部」和「未读」按钮 ===\n")

    cap = DesktopCapture()
    window = cap.find_window()
    if not window:
        print("未找到 BOSS 直聘窗口")
        return

    print(f"窗口信息: x={window['x']}, y={window['y']}, width={window['width']}, height={window['height']}\n")

    cap.activate_window()
    await asyncio.sleep(1.0)

    screenshot_path = cap.screenshot("detect")
    print(f"截图: {screenshot_path}\n")

    items = ocr_screenshot_with_boxes(screenshot_path)

    print("--- 「约面试」位置 ---")
    for item in items:
        if item["text"].strip() == "约面试":
            img_x, img_y = item["center_x"], item["center_y"]
            screen_x, screen_y = cap.img_to_screen(img_x, img_y)
            print(f"  OCR坐标: ({img_x}, {img_y})  →  屏幕坐标: ({screen_x}, {screen_y})  conf={item['confidence']:.3f}")

    # print("\n--- 「未读」位置 ---")
    # for item in items:
    #     if item["text"].strip() == "未读":
    #         img_x, img_y = item["center_x"], item["center_y"]
    #         screen_x, screen_y = cap.img_to_screen(img_x, img_y)
    #         print(f"  OCR坐标: ({img_x}, {img_y})  →  屏幕坐标: ({screen_x}, {screen_y})  conf={item['confidence']:.3f}")

    print("\n--- 当前 settings.yaml 配置 ---")
    from src.utils.config_loader import load_config
    config = load_config()
    bp = config.screen.interview_button
    if bp:
        in_sx, in_sy = cap.img_to_screen(bp.img_x, bp.img_y)
        # unread_sx, unread_sy = cap.img_to_screen(bp.unread_button.img_x, bp.unread_button.img_y)
        print(f"  约面试按钮: img=({bp.img_x}, {bp.img_y})  →  屏幕=({in_sx}, {in_sy})")
        # print(f"  未读按钮: img=({bp.unread_button.img_x}, {bp.unread_button.img_y})  →  屏幕=({unread_sx}, {unread_sy})")


if __name__ == "__main__":
    asyncio.run(main())
