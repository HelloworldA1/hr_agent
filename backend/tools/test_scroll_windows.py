"""
Windows 滚动功能测试脚本
测试 BOSS 直聘聊天列表和对话区域的滚动是否正常

用法：
  python tools/test_scroll_windows.py

启动后：
  1. 切换到 BOSS 直聘窗口
  2. 在聊天列表区域向下滚动 3 次
  3. 等待 3 秒
  4. 在聊天列表区域向上滚动 3 次
  5. 等待 3 秒
  6. 在对话区域向下滚动 3 次
  7. 等待 3 秒
  8. 在对话区域向上滚动 3 次
  9. 完成
"""
import ctypes
import sys
import time

import pyautogui

if sys.platform != "win32":
    print("此脚本仅支持 Windows")
    sys.exit(1)

import win32gui
import win32con
import win32com.client

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

pyautogui.FAILSAFE = False


def find_boss_window():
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
        sys.exit(1)
    rect = win32gui.GetWindowRect(hwnd)
    return hwnd, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]


def activate(hwnd):
    try:
        title = win32gui.GetWindowText(hwnd)
        shell = win32com.client.Dispatch("WScript.Shell")
        shell.AppActivate(title)
        time.sleep(1.0)
    except Exception:
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
        time.sleep(0.2)
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.5)
        win32gui.SetForegroundWindow(hwnd)


def scroll_at(x, y, amount, label=""):
    """移动到坐标并滚动 — 与系统代码一致的逻辑"""
    print(f"  移动到 ({x}, {y}) — {label}")
    pyautogui.moveTo(x, y)
    time.sleep(0.3)
    direction = "下" if amount < 0 else "上"
    # 与 capture_windows.py 一致：amount * 10，分 3 次发送
    scroll_val = amount * 10
    print(f"  滚动{direction} (单次={scroll_val}, 共3次, 总量={scroll_val*3})...")
    for i in range(3):
        pyautogui.scroll(scroll_val, x=x, y=y)
        time.sleep(0.15)
    print(f"  完成\n")


def main():
    hwnd, win_x, win_y, win_w, win_h = find_boss_window()
    print(f"找到 BOSS 窗口: 位置({win_x},{win_y}) 尺寸{win_w}x{win_h}\n")

    # 聊天列表区域坐标（左侧 20% 宽度，垂直居中）
    list_x = int(win_x + win_w * 0.2)
    list_y = int(win_y + win_h * 0.5)

    # 对话区域坐标（右侧 65% 宽度，垂直居中）
    dialog_x = int(win_x + win_w * 0.65)
    dialog_y = int(win_y + win_h * 0.5)

    print(f"聊天列表区域: ({list_x}, {list_y})")
    print(f"对话区域: ({dialog_x}, {dialog_y})\n")

    # 激活窗口
    print("激活 BOSS 窗口...")
    activate(hwnd)
    time.sleep(1)

    # 测试1: 聊天列表向下滚动
    print("=== 测试1: 聊天列表向下滚动 ===")
    scroll_at(list_x, list_y, -5, "聊天列表")
    time.sleep(3)

    # 测试2: 聊天列表向上滚动
    print("=== 测试2: 聊天列表向上滚动 ===")
    scroll_at(list_x, list_y, 5, "聊天列表")
    time.sleep(3)

    # 测试3: 对话区域向下滚动
    print("=== 测试3: 对话区域向下滚动 ===")
    scroll_at(dialog_x, dialog_y, -5, "对话区域")
    time.sleep(3)

    # 测试4: 对话区域向上滚动
    print("=== 测试4: 对话区域向上滚动 ===")
    scroll_at(dialog_x, dialog_y, 5, "对话区域")
    time.sleep(1)

    print("=== 全部测试完成 ===")


if __name__ == "__main__":
    main()
