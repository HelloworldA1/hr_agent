"""
跨平台窗口管理工具 — 获取/切换前台应用
"""
from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("utils.window")


def get_foreground_app() -> str | None:
    """获取当前前台应用名称/窗口标题"""
    config = load_config()
    if config.platform == "windows":
        return _get_foreground_windows()
    else:
        return _get_foreground_macos()


def activate_app(app_name: str):
    """将指定应用切到前台"""
    config = load_config()
    if config.platform == "windows":
        _activate_windows(app_name)
    else:
        _activate_macos(app_name)


def _get_foreground_macos() -> str | None:
    import subprocess
    result = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first application process whose frontmost is true'],
        capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _activate_macos(app_name: str):
    import subprocess
    subprocess.run(
        ["osascript", "-e", f'tell application "{app_name}" to activate'],
        capture_output=True,
    )


def _get_foreground_windows() -> str | None:
    try:
        import win32gui
        hwnd = win32gui.GetForegroundWindow()
        if hwnd:
            return win32gui.GetWindowText(hwnd)
    except Exception:
        pass
    return None


def _activate_windows(app_name: str):
    """跨虚拟桌面激活指定窗口"""
    import time
    try:
        import win32gui
        import win32con
        import win32com.client

        def _find_window(hwnd, _):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if app_name in title:
                    results.append(hwnd)

        results = []
        win32gui.EnumWindows(_find_window, None)
        if not results:
            return

        hwnd = results[0]

        # 方法1: WScript.Shell.AppActivate（跨虚拟桌面）
        try:
            title = win32gui.GetWindowText(hwnd)
            if title:
                shell = win32com.client.Dispatch("WScript.Shell")
                shell.AppActivate(title)
                time.sleep(0.3)
                if win32gui.GetForegroundWindow() == hwnd:
                    return
        except Exception:
            pass

        # 方法2: 最小化再还原
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            time.sleep(0.2)
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.3)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass

    except Exception as e:
        log.warning("activate_windows_failed", app=app_name, error=str(e))
