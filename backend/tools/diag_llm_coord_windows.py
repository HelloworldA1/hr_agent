"""
LLM 坐标诊断脚本 — 检查截图尺寸 vs 窗口尺寸是否匹配
"""
import ctypes
import sys

if sys.platform != "win32":
    print("仅支持 Windows")
    sys.exit(1)

import win32gui
import win32ui
import win32con
from PIL import Image

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass


def main():
    # 查找窗口
    hwnd = win32gui.FindWindow(None, "BOSS直聘")
    if not hwnd:
        results = []
        def _cb(h, _):
            if win32gui.IsWindowVisible(h) and "BOSS" in win32gui.GetWindowText(h):
                results.append(h)
        win32gui.EnumWindows(_cb, None)
        if results:
            hwnd = results[0]
    if not hwnd:
        print("未找到 BOSS 直聘窗口")
        return

    # GetWindowRect（包含边框）
    rect = win32gui.GetWindowRect(hwnd)
    win_x, win_y, win_x2, win_y2 = rect
    rect_width = win_x2 - win_x
    rect_height = win_y2 - win_y

    # GetClientRect（不含边框，纯客户区）
    client_rect = win32gui.GetClientRect(hwnd)
    client_width = client_rect[2]
    client_height = client_rect[3]

    # 客户区左上角在屏幕上的位置
    import win32api
    client_origin = win32gui.ClientToScreen(hwnd, (0, 0))

    print(f"=== 窗口信息 ===")
    print(f"GetWindowRect: ({win_x}, {win_y}) -> ({win_x2}, {win_y2})")
    print(f"  窗口总尺寸（含边框）: {rect_width} x {rect_height}")
    print(f"GetClientRect: {client_width} x {client_height}")
    print(f"  客户区左上角屏幕坐标: {client_origin}")
    print(f"  边框宽度: 左={client_origin[0]-win_x}, 上={client_origin[1]-win_y}")
    print()

    # PrintWindow 截图
    hwndDC = win32gui.GetWindowDC(hwnd)
    mfcDC = win32ui.CreateDCFromHandle(hwndDC)
    saveDC = mfcDC.CreateCompatibleDC()

    saveBitMap = win32ui.CreateBitmap()
    saveBitMap.CreateCompatibleBitmap(mfcDC, rect_width, rect_height)
    saveDC.SelectObject(saveBitMap)

    result = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)
    print(f"PrintWindow 返回值: {result} (1=成功, 0=失败用BitBlt)")

    bmpinfo = saveBitMap.GetInfo()
    bmpstr = saveBitMap.GetBitmapBits(True)
    bmp_width = bmpinfo["bmWidth"]
    bmp_height = bmpinfo["bmHeight"]

    print(f"截图实际像素: {bmp_width} x {bmp_height}")
    print()

    win32gui.DeleteObject(saveBitMap.GetHandle())
    saveDC.DeleteDC()
    mfcDC.DeleteDC()
    win32gui.ReleaseDC(hwnd, hwndDC)

    # 分析
    print(f"=== 分析 ===")
    if bmp_width == rect_width and bmp_height == rect_height:
        print(f"截图尺寸 = GetWindowRect 尺寸 ✓")
    else:
        print(f"截图尺寸 != GetWindowRect 尺寸 ✗")
        print(f"  比例: {bmp_width/rect_width:.2f}x, {bmp_height/rect_height:.2f}x")

    print()
    print(f"=== 坐标转换建议 ===")
    print(f"当前 screenshot_for_coord resize 到: {rect_width} x {rect_height}")
    print(f"当前 llm_to_screen: screen = ({win_x} + llm_x, {win_y} + llm_y)")
    print()
    print(f"如果 LLM 看到的图是 resize 到 {rect_width}x{rect_height}:")
    print(f"  LLM 坐标 (100, 50) 对应屏幕 ({win_x+100}, {win_y+50})")
    print()
    print(f"但实际客户区起点是 {client_origin}:")
    print(f"  如果 PrintWindow 包含标题栏，LLM 坐标是对的（从窗口左上角含标题栏算）")
    print(f"  如果 PrintWindow flag=3 只截客户区，LLM 坐标应该加 client_origin 而非 win_xy")
    print()

    # 实测：用 flag=3 截图保存，肉眼确认
    # 再用 flag=0 截图对比
    for flag, name in [(3, "flag3_client"), (0, "flag0_full")]:
        hwndDC2 = win32gui.GetWindowDC(hwnd)
        mfcDC2 = win32ui.CreateDCFromHandle(hwndDC2)
        saveDC2 = mfcDC2.CreateCompatibleDC()
        bmp2 = win32ui.CreateBitmap()
        bmp2.CreateCompatibleBitmap(mfcDC2, rect_width, rect_height)
        saveDC2.SelectObject(bmp2)
        ctypes.windll.user32.PrintWindow(hwnd, saveDC2.GetSafeHdc(), flag)
        info2 = bmp2.GetInfo()
        bits2 = bmp2.GetBitmapBits(True)
        img = Image.frombuffer("RGB", (info2["bmWidth"], info2["bmHeight"]), bits2, "raw", "BGRX", 0, 1)
        path = f"data/screenshots/diag_{name}.png"
        img.save(path)
        print(f"已保存诊断截图: {path} ({info2['bmWidth']}x{info2['bmHeight']})")
        win32gui.DeleteObject(bmp2.GetHandle())
        saveDC2.DeleteDC()
        mfcDC2.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwndDC2)


if __name__ == "__main__":
    main()
