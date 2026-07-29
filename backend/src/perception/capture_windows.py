"""
Windows 平台桌面截图实现 — 使用 pywin32 + mss + Pillow
"""
from __future__ import annotations

import ctypes
import os
import shutil
from datetime import datetime
from pathlib import Path

import pyautogui
from PIL import Image

from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("perception.capture_windows")

try:
    import win32gui
    import win32ui
    import win32con
    import win32process
except ImportError:
    raise ImportError("pywin32 is required on Windows: pip install pywin32")


def _get_dpi_scale() -> float:
    """获取系统 DPI 缩放比例"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    dpi = ctypes.windll.user32.GetDpiForSystem()
    return dpi / 96.0


class WindowsDesktopCapture:
    """Windows 平台 BOSS 直聘桌面客户端窗口截图工具"""

    def __init__(self):
        config = load_config()
        self._app_name = config.screen.boss_app_name
        self._retina_scale = config.screen.retina_scale
        self._screenshots_dir = Path(config.persistence.screenshots_dir)
        self._window_info: dict | None = None
        self._previous_hwnd: int | None = None
        self._dpi_scale = _get_dpi_scale()

    def find_window(self) -> dict | None:
        """
        找到 BOSS 主窗口（面积最大的匹配窗口）
        返回: {"hwnd": int, "x": int, "y": int, "width": int, "height": int}
        """
        results = []

        def _enum_callback(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd)
            if self._app_name in title:
                rect = win32gui.GetWindowRect(hwnd)
                x, y, x2, y2 = rect
                width = x2 - x
                height = y2 - y
                if width > 100 and height > 100:
                    results.append({
                        "hwnd": hwnd,
                        "x": x,
                        "y": y,
                        "width": width,
                        "height": height,
                    })

        win32gui.EnumWindows(_enum_callback, None)

        if not results:
            self._window_info = None
            log.warning("window_not_found", app_name=self._app_name)
            return None

        best = max(results, key=lambda w: w["width"] * w["height"])
        self._window_info = best
        log.info("window_found", hwnd=best["hwnd"], size=f"{best['width']}x{best['height']}")
        return best

    def screenshot(self, stage: str = "detect", candidate_id: str | None = None) -> str:
        """
        截取 BOSS 窗口（使用 PrintWindow API，支持被遮挡的窗口）
        返回: 图片保存路径
        """
        window = self.find_window()
        if window is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口，请确认客户端已打开")

        hwnd = window["hwnd"]
        width = window["width"]
        height = window["height"]

        hwndDC = win32gui.GetWindowDC(hwnd)
        mfcDC = win32ui.CreateDCFromHandle(hwndDC)
        saveDC = mfcDC.CreateCompatibleDC()

        saveBitMap = win32ui.CreateBitmap()
        saveBitMap.CreateCompatibleBitmap(mfcDC, width, height)
        saveDC.SelectObject(saveBitMap)

        result = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)
        if result == 0:
            saveDC.BitBlt((0, 0), (width, height), mfcDC, (0, 0), win32con.SRCCOPY)

        bmpinfo = saveBitMap.GetInfo()
        bmpstr = saveBitMap.GetBitmapBits(True)

        img = Image.frombuffer(
            "RGB",
            (bmpinfo["bmWidth"], bmpinfo["bmHeight"]),
            bmpstr, "raw", "BGRX", 0, 1,
        )

        win32gui.DeleteObject(saveBitMap.GetHandle())
        saveDC.DeleteDC()
        mfcDC.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwndDC)

        if candidate_id:
            save_dir = self._screenshots_dir / "candidates" / candidate_id / stage
        else:
            save_dir = self._screenshots_dir / "detect"

        save_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = save_dir / f"{timestamp}.png"
        img.save(str(save_path), "PNG")

        log.info("screenshot_saved", path=str(save_path))
        return str(save_path)

    def activate_window(self):
        """将 BOSS 切到前台（支持跨虚拟桌面）"""
        self._previous_hwnd = win32gui.GetForegroundWindow()

        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            return

        hwnd = self._window_info["hwnd"]
        self._switch_to_window(hwnd)
        log.info("window_activated", app_name=self._app_name)

    def switch_back(self):
        """切回之前的前台窗口（支持跨虚拟桌面）"""
        if self._previous_hwnd and win32gui.IsWindow(self._previous_hwnd):
            self._switch_to_window(self._previous_hwnd)
            log.info("switched_back", hwnd=self._previous_hwnd)

    @staticmethod
    def _switch_to_window(hwnd):
        """跨虚拟桌面切换到指定窗口"""
        import time
        import win32com.client

        # 方法1: WScript.Shell.AppActivate（最可靠的跨虚拟桌面方式）
        try:
            title = win32gui.GetWindowText(hwnd)
            if title:
                shell = win32com.client.Dispatch("WScript.Shell")
                shell.AppActivate(title)
                time.sleep(1.0)
                if win32gui.GetForegroundWindow() == hwnd:
                    return
        except Exception:
            pass

        # 方法2: 最小化再还原（强制 Windows 切换到该窗口所在桌面）
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            time.sleep(0.5)
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(1.0)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass

        # 方法3: fallback
        try:
            ctypes.windll.user32.SwitchToThisWindow(hwnd, True)
        except Exception:
            pass

    def img_to_screen(self, img_x: int, img_y: int) -> tuple[int, int]:
        """
        截图像素坐标 → 屏幕坐标
        Windows 下 PrintWindow 截图分辨率 = 窗口实际像素大小，
        retina_scale 用于处理高 DPI 缩放
        """
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        screen_x = int(self._window_info["x"] + img_x / self._retina_scale)
        screen_y = int(self._window_info["y"] + img_y / self._retina_scale)
        return screen_x, screen_y

    # LLM 定位用的标准尺寸（与 macOS 保持一致）
    _LLM_WIDTH = 1280
    _LLM_HEIGHT = 716

    def screenshot_for_coord(self, stage: str = "detect", candidate_id: str | None = None) -> str:
        """
        截取窗口并 resize 到 1280×716 标准尺寸，用于 LLM 坐标定位任务。
        LLM 返回的坐标可直接通过 llm_to_screen() 转换为屏幕坐标。
        """
        full_path = self.screenshot(stage, candidate_id)
        img = Image.open(full_path)

        resized = img.resize((self._LLM_WIDTH, self._LLM_HEIGHT), Image.LANCZOS)

        coord_path = full_path.replace(".png", "_coord.png")
        resized.save(coord_path)
        log.info("screenshot_for_coord_saved", path=coord_path, size=f"{self._LLM_WIDTH}x{self._LLM_HEIGHT}")
        return coord_path

    def llm_to_screen(self, llm_x: int, llm_y: int) -> tuple[int, int]:
        """
        LLM 坐标（1280×716 空间）→ 屏幕坐标（pyautogui 空间）。
        LLM 分析的是 resize 到 1280×716 的图，需要按比例缩放回实际窗口尺寸。
        """
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        # 按比例缩放：LLM 坐标 / 1280 * 实际窗口宽度
        scale_x = self._window_info["width"] / self._LLM_WIDTH
        scale_y = self._window_info["height"] / self._LLM_HEIGHT

        screen_x = int(self._window_info["x"] + llm_x * scale_x)
        screen_y = int(self._window_info["y"] + llm_y * scale_y)
        return screen_x, screen_y

    def cleanup_detect(self, keep_rounds: int = 3):
        """清理 detect/ 目录，只保留最近 keep_rounds 张截图"""
        detect_dir = self._screenshots_dir / "detect"
        if not detect_dir.exists():
            return

        files = sorted(detect_dir.glob("*.png"))
        if len(files) <= keep_rounds:
            return

        to_delete = files[:-keep_rounds]
        for f in to_delete:
            f.unlink()

    def cleanup_candidate(self, candidate_id: str):
        """删除某候选人的所有截图"""
        candidate_dir = self._screenshots_dir / "candidates" / candidate_id
        if candidate_dir.exists():
            shutil.rmtree(candidate_dir)

    def screenshot_to_round(self, round_dir: Path, page_num: int) -> str:
        """截图并保存到指定 round 目录"""
        window = self.find_window()
        if window is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口，请确认客户端已打开")

        hwnd = window["hwnd"]
        width = window["width"]
        height = window["height"]

        hwndDC = win32gui.GetWindowDC(hwnd)
        mfcDC = win32ui.CreateDCFromHandle(hwndDC)
        saveDC = mfcDC.CreateCompatibleDC()

        saveBitMap = win32ui.CreateBitmap()
        saveBitMap.CreateCompatibleBitmap(mfcDC, width, height)
        saveDC.SelectObject(saveBitMap)

        result = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 3)
        if result == 0:
            saveDC.BitBlt((0, 0), (width, height), mfcDC, (0, 0), win32con.SRCCOPY)

        bmpinfo = saveBitMap.GetInfo()
        bmpstr = saveBitMap.GetBitmapBits(True)

        img = Image.frombuffer(
            "RGB",
            (bmpinfo["bmWidth"], bmpinfo["bmHeight"]),
            bmpstr, "raw", "BGRX", 0, 1,
        )

        win32gui.DeleteObject(saveBitMap.GetHandle())
        saveDC.DeleteDC()
        mfcDC.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwndDC)

        round_dir.mkdir(parents=True, exist_ok=True)
        save_path = round_dir / f"page_{page_num}.png"
        img.save(str(save_path), "PNG")

        log.info("screenshot_to_round", path=str(save_path), page=page_num)
        return str(save_path)

    def scroll_chat_list(self, direction: str = "down", amount: int = 5):
        """在 BOSS 聊天列表区域滚动"""
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        list_x = int(self._window_info["x"] + self._window_info["width"] * 0.2)
        list_y = int(self._window_info["y"] + self._window_info["height"] * 0.5)

        pyautogui.moveTo(list_x, list_y)
        import time
        time.sleep(0.2)
        # Windows 滚动单位较小，乘以 10 对齐 macOS 的滚动幅度
        scroll_val = -amount * 10 if direction == "down" else amount * 10
        for _ in range(3):
            pyautogui.scroll(scroll_val, x=list_x, y=list_y)
            time.sleep(0.1)

        log.info("scroll_chat_list", direction=direction, amount=amount)

    def scroll_chat_dialog(self, direction: str = "down", amount: int = 5):
        """在 BOSS 右侧对话区域滚动"""
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        dialog_x = int(self._window_info["x"] + self._window_info["width"] * 0.65)
        dialog_y = int(self._window_info["y"] + self._window_info["height"] * 0.5)

        pyautogui.moveTo(dialog_x, dialog_y)
        import time
        time.sleep(0.2)
        scroll_val = -amount * 10 if direction == "down" else amount * 10
        for _ in range(3):
            pyautogui.scroll(scroll_val, x=dialog_x, y=dialog_y)
            time.sleep(0.1)

        log.info("scroll_chat_dialog", direction=direction, amount=amount)
