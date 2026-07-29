"""
坐标点位验证工具 — 按顺序移动鼠标到所有已配置的坐标点位
仅移动，不点击！用于肉眼确认坐标是否准确。

用法：
  python tools/coord_verify.py

启动后：
  1. 自动切换到 BOSS 直聘所在的虚拟桌面
  2. 依次移动鼠标到每个配置的点位，停留 3 秒
  3. 全部完成后切回原来的虚拟桌面

支持平台：macOS / Windows
"""
import sys
import time

import pyautogui
import yaml
from pathlib import Path

pyautogui.FAILSAFE = False


def load_settings():
    config_path = Path(__file__).parent.parent / "config" / "settings.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def img_to_screen(img_x, img_y, win_x, win_y, scale):
    """截图像素坐标转屏幕坐标"""
    return int(win_x + img_x / scale), int(win_y + img_y / scale)


def collect_points(screen):
    """从配置中收集所有点位"""
    points = []

    bp = screen.get("button_positions", {})
    if bp.get("all_button"):
        points.append(("「全部」按钮", bp["all_button"]["img_x"], bp["all_button"]["img_y"]))
    if bp.get("unread_button"):
        points.append(("「未读」按钮", bp["unread_button"]["img_x"], bp["unread_button"]["img_y"]))

    simple_keys = [
        ("input_box", "输入框"),
        ("not_suitable_button", "「不合适」按钮"),
        ("interview_button", "「约面试」按钮"),
        ("recommend_tab", "推荐页 Tab"),
        ("messages_tab", "消息页 Tab"),
        ("close_popup", "关闭弹窗(X)"),
    ]
    for key, label in simple_keys:
        p = screen.get(key)
        if p and "img_x" in p and "img_y" in p:
            points.append((label, p["img_x"], p["img_y"]))

    region = screen.get("refresh_region")
    if region:
        cx = (region["x_min"] + region["x_max"]) // 2
        cy = (region["y_min"] + region["y_max"]) // 2
        points.append(("刷新区域-中心", cx, cy))

    return points


# ==================== macOS 实现 ====================

def _macos_find_boss_window(app_name):
    """macOS: 通过 AppleScript 查找 BOSS 直聘窗口位置（与 mouse_tracker 保持一致）"""
    import subprocess

    script = f'''
    tell application "System Events"
        set bossList to (every process whose name contains "{app_name}")
        if (count of bossList) > 0 then
            set bossProc to item 1 of bossList
            tell bossProc
                set frontWindow to front window
                set {{x, y}} to position of frontWindow
                set {{w, h}} to size of frontWindow
            end tell
            return (x as text) & "," & (y as text) & "," & (w as text) & "," & (h as text)
        end if
    end tell
    '''
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    output = result.stdout.strip()
    if not output or result.returncode != 0:
        print(f"警告: AppleScript 获取窗口位置失败，使用 (0,0) 作为基准（与 mouse_tracker 一致）")
        return {"x": 0, "y": 0, "width": 0, "height": 0}

    parts = output.split(",")
    return {
        "x": int(parts[0]),
        "y": int(parts[1]),
        "width": int(parts[2]),
        "height": int(parts[3]),
    }


def _macos_get_previous_app():
    """macOS: 获取当前前台应用名"""
    import subprocess
    result = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first application process whose frontmost is true'],
        capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _macos_activate_app(app_name):
    """macOS: 将指定应用切到前台"""
    import subprocess
    subprocess.run(
        ["osascript", "-e", f'tell application "{app_name}" to activate'],
        capture_output=True,
    )
    time.sleep(0.5)


def main_macos():
    cfg = load_settings()
    screen = cfg.get("screen", {})
    scale = screen.get("retina_scale", 2)
    app_name = screen.get("boss_app_name", "BOSS直聘")

    points = collect_points(screen)
    if not points:
        print("未找到任何已配置的坐标点位")
        return

    # 记录当前前台应用
    prev_app = _macos_get_previous_app()
    print(f"当前前台应用: {prev_app}")

    # 激活 BOSS 窗口后获取位置（确保 front window 存在，与 tracker 行为一致）
    print("切换到 BOSS 直聘...")
    _macos_activate_app(app_name)
    time.sleep(1)

    win_info = _macos_find_boss_window(app_name)
    win_x = win_info["x"]
    win_y = win_info["y"]
    print(f"BOSS 窗口基准: ({win_x},{win_y})")
    print(f"缩放倍率: {scale}")
    print(f"共 {len(points)} 个点位待验证\n")

    # 依次移动到每个点位
    for i, (label, img_x, img_y) in enumerate(points, 1):
        sx, sy = img_to_screen(img_x, img_y, win_x, win_y, scale)
        print(f"  [{i}/{len(points)}] {label}: img({img_x},{img_y}) -> screen({sx},{sy})")
        pyautogui.moveTo(sx, sy, duration=0.5)
        time.sleep(3)

    print(f"\n全部 {len(points)} 个点位验证完毕")
    print("切回原窗口...")
    time.sleep(0.5)

    # 切回
    if prev_app:
        _macos_activate_app(prev_app)
    print("完成")


# ==================== Windows 实现 ====================

def main_windows():
    import ctypes
    import win32gui
    import win32con
    import win32com.client

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    def find_boss_window():
        """查找 BOSS 直聘窗口"""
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
            print("未找到 BOSS 直聘窗口，请确认客户端已打开")
            sys.exit(1)

        rect = win32gui.GetWindowRect(hwnd)
        return hwnd, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]

    def switch_to_desktop_of_window(hwnd):
        shell = win32com.client.Dispatch("WScript.Shell")

        try:
            title = win32gui.GetWindowText(hwnd)
            if title:
                shell.AppActivate(title)
                time.sleep(0.5)
                fg = win32gui.GetForegroundWindow()
                if fg == hwnd:
                    return True
        except Exception:
            pass

        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            time.sleep(0.3)
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.5)
            win32gui.SetForegroundWindow(hwnd)
            time.sleep(0.3)
            return True
        except Exception:
            pass

        try:
            ctypes.windll.user32.SwitchToThisWindow(hwnd, True)
            time.sleep(0.5)
            return True
        except Exception:
            pass

        return False

    def switch_back_to_desktop(prev_hwnd):
        if not prev_hwnd or not win32gui.IsWindow(prev_hwnd):
            return

        shell = win32com.client.Dispatch("WScript.Shell")
        try:
            title = win32gui.GetWindowText(prev_hwnd)
            if title:
                shell.AppActivate(title)
                time.sleep(0.5)
                return
        except Exception:
            pass

        try:
            win32gui.ShowWindow(prev_hwnd, win32con.SW_MINIMIZE)
            time.sleep(0.2)
            win32gui.ShowWindow(prev_hwnd, win32con.SW_RESTORE)
            time.sleep(0.3)
            win32gui.SetForegroundWindow(prev_hwnd)
        except Exception:
            pass

    cfg = load_settings()
    screen = cfg.get("screen", {})
    scale = screen.get("retina_scale", 1)

    points = collect_points(screen)
    if not points:
        print("未找到任何已配置的坐标点位")
        return

    # 记录当前前台窗口
    prev_hwnd = win32gui.GetForegroundWindow()
    print(f"当前窗口: {win32gui.GetWindowText(prev_hwnd)}")

    # 查找 BOSS 窗口
    boss_hwnd, win_x, win_y, win_w, win_h = find_boss_window()
    print(f"找到 BOSS 窗口: 位置({win_x},{win_y}) 尺寸{win_w}x{win_h}")
    print(f"缩放倍率: {scale}")
    print(f"共 {len(points)} 个点位待验证\n")

    # 切换到 BOSS 所在桌面
    print("切换到 BOSS 所在桌面...")
    switched = switch_to_desktop_of_window(boss_hwnd)
    if not switched:
        print("警告: 桌面切换可能失败，尝试继续...")
    time.sleep(1)

    # 切换后重新获取窗口位置（虚拟桌面切换后坐标可能变化）
    rect = win32gui.GetWindowRect(boss_hwnd)
    win_x, win_y = rect[0], rect[1]

    # 依次移动到每个点位
    for i, (label, img_x, img_y) in enumerate(points, 1):
        sx, sy = img_to_screen(img_x, img_y, win_x, win_y, scale)
        print(f"  [{i}/{len(points)}] {label}: img({img_x},{img_y}) -> screen({sx},{sy})")
        pyautogui.moveTo(sx, sy, duration=0.5)
        time.sleep(3)

    print(f"\n全部 {len(points)} 个点位验证完毕")
    print("切回原窗口...")
    time.sleep(0.5)

    # 切回
    switch_back_to_desktop(prev_hwnd)
    print("完成")


# ==================== 入口 ====================

def main():
    if sys.platform == "darwin":
        main_macos()
    elif sys.platform == "win32":
        main_windows()
    else:
        print(f"不支持的平台: {sys.platform}")
        sys.exit(1)


if __name__ == "__main__":
    main()
