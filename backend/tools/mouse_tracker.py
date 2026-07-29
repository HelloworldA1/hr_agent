"""
实时鼠标坐标追踪器（悬浮置顶小窗）— 跨平台
显示的是截图像素坐标(img_x, img_y)，可直接填入 settings.yaml

用法：
  conda activate agent_env
  python tools/mouse_tracker.py

然后切到 BOSS 客户端桌面，把鼠标移到目标按钮上，读取窗口中的数字。
按 Ctrl+C 或关闭小窗退出。
"""
import ctypes
import sys
import tkinter as tk

import pyautogui

if sys.platform == "win32":
    import win32gui

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    def get_boss_window_position():
        hwnd = win32gui.FindWindow(None, "BOSS直聘")
        if not hwnd:
            results = []
            def _cb(h, _):
                if win32gui.IsWindowVisible(h) and "BOSS" in win32gui.GetWindowText(h):
                    results.append(h)
            win32gui.EnumWindows(_cb, None)
            if results:
                hwnd = results[0]
        if hwnd:
            rect = win32gui.GetWindowRect(hwnd)
            return rect[0], rect[1], hwnd
        return 0, 0, None

    DPI_SCALE = 1
else:
    import subprocess

    def _activate_boss():
        """确保 BOSS 在前台，AppleScript 才能获取 front window"""
        subprocess.run(
            ["osascript", "-e", 'tell application "BOSS直聘" to activate'],
            capture_output=True,
        )
        import time
        time.sleep(0.5)

    def get_boss_window_position():
        script = '''
        tell application "System Events"
            set bossList to (every process whose name contains "BOSS")
            if (count of bossList) > 0 then
                set bossProc to item 1 of bossList
                tell bossProc
                    set frontWindow to front window
                    set {x, y} to position of frontWindow
                end tell
                return (x as text) & "," & (y as text)
            end if
        end tell
        '''
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        output = result.stdout.strip()
        if not output or result.returncode != 0:
            return 0, 0, None
        parts = output.split(",")
        return int(parts[0]), int(parts[1]), None

    DPI_SCALE = 2


# 读取配置中的 retina_scale
try:
    import yaml
    from pathlib import Path
    config_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    DPI_SCALE = cfg.get("screen", {}).get("retina_scale", DPI_SCALE)
except Exception:
    pass

try:
    if sys.platform == "darwin":
        _activate_boss()
    win_x, win_y, boss_hwnd = get_boss_window_position()
except Exception:
    win_x, win_y, boss_hwnd = 0, 0, None

root = tk.Tk()
root.title("坐标追踪")
root.attributes("-topmost", True)
root.geometry("320x100+50+50")
root.configure(bg="black")
root.resizable(False, False)


def _make_sticky_on_windows():
    """
    让 tkinter 窗口在 Windows 所有虚拟桌面上可见。
    通过设置 WS_EX_TOOLWINDOW + HWND_TOPMOST 实现。
    """
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()

        GWL_EXSTYLE = -20
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_TOPMOST = 0x00000008

        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = style | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)

        HWND_TOPMOST = -1
        SWP_NOMOVE = 0x0002
        SWP_NOSIZE = 0x0001
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        ctypes.windll.user32.SetWindowPos(
            hwnd, HWND_TOPMOST, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED
        )
    except Exception:
        pass


def _make_sticky_on_macos():
    """让窗口显示在所有 macOS 桌面(Spaces)"""
    try:
        import AppKit
        for window in AppKit.NSApplication.sharedApplication().windows():
            window.setCollectionBehavior_(
                AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
            )
    except Exception:
        pass


if sys.platform == "win32":
    root.after(100, _make_sticky_on_windows)
elif sys.platform == "darwin":
    root.after(100, _make_sticky_on_macos)


label = tk.Label(
    root, text="移动鼠标到按钮上", font=("Consolas", 18), fg="lime", bg="black"
)
label.pack(expand=True, fill="both")

info_label = tk.Label(
    root,
    text=f"BOSS窗口偏移: ({win_x}, {win_y}) | scale={DPI_SCALE}",
    font=("Consolas", 9),
    fg="gray",
    bg="black",
)
info_label.pack()


def update():
    global win_x, win_y
    # 实时刷新 BOSS 窗口位置（窗口可能被拖动）
    if sys.platform == "win32" and boss_hwnd:
        try:
            rect = win32gui.GetWindowRect(boss_hwnd)
            win_x, win_y = rect[0], rect[1]
        except Exception:
            pass

    mx, my = pyautogui.position()
    img_x = (mx - win_x) * DPI_SCALE
    img_y = (my - win_y) * DPI_SCALE
    label.config(text=f"img: ({img_x}, {img_y})")
    info_label.config(text=f"BOSS偏移: ({win_x},{win_y}) | scale={DPI_SCALE}")
    root.after(50, update)


update()
root.mainloop()
