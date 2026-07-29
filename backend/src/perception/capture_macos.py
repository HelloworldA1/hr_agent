from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pyautogui
import Quartz
from PIL import Image

from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("perception.capture")


class MacDesktopCapture:
    """macOS 平台 BOSS 直聘桌面客户端窗口截图工具"""

    def __init__(self):
        config = load_config()
        self._app_name = config.screen.boss_app_name
        self._retina_scale = config.screen.retina_scale
        self._screenshots_dir = Path(config.persistence.screenshots_dir)
        self._window_info: dict | None = None

    def find_window(self) -> dict | None:
        """
        找到 BOSS 主窗口（面积最大的那个）
        返回: {"id": int, "x": float, "y": float, "width": float, "height": float}
        """
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionAll,
            Quartz.kCGNullWindowID,
        )

        best = None
        best_area = 0

        for w in windows:
            owner = w.get("kCGWindowOwnerName", "")
            if self._app_name not in owner:
                continue

            bounds = w.get("kCGWindowBounds", {})
            width = float(bounds.get("Width", 0))
            height = float(bounds.get("Height", 0))
            area = width * height

            if area > best_area:
                best_area = area
                best = {
                    "id": int(w.get("kCGWindowNumber")),
                    "x": float(bounds.get("X", 0)),
                    "y": float(bounds.get("Y", 0)),
                    "width": width,
                    "height": height,
                }

        self._window_info = best
        if best:
            log.info("window_found", window_id=best["id"], size=f"{best['width']}x{best['height']}")
        else:
            log.warning("window_not_found", app_name=self._app_name)

        return best

    def screenshot(self, stage: str = "detect", candidate_id: str | None = None) -> str:
        """
        截取 BOSS 窗口
        stage: 逻辑阶段名 ("detect", "open_and_read", "check_resume", "send_message")
        candidate_id: 候选人ID，None 则保存到 detect/ 公共目录
        返回: 图片保存路径
        """
        window = self.find_window()
        if window is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口，请确认客户端已打开")

        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionIncludingWindow,
            window["id"],
            Quartz.kCGWindowImageBoundsIgnoreFraming,
        )

        if image is None:
            raise RuntimeError("截图失败，请检查屏幕录制权限是否已授予")

        # 确定保存路径
        if candidate_id:
            save_dir = self._screenshots_dir / "candidates" / candidate_id / stage
        else:
            save_dir = self._screenshots_dir / "detect"

        save_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = save_dir / f"{timestamp}.png"

        # 保存为 PNG
        url = Quartz.CFURLCreateFromFileSystemRepresentation(
            None, str(save_path).encode(), len(str(save_path).encode()), False
        )
        dest = Quartz.CGImageDestinationCreateWithURL(url, "public.png", 1, None)
        Quartz.CGImageDestinationAddImage(dest, image, None)
        Quartz.CGImageDestinationFinalize(dest)

        log.info("screenshot_saved", path=str(save_path))
        return str(save_path)

    def activate_window(self):
        """将 BOSS 切到前台（点击操作前调用），记住之前的前台应用"""
        # 记住当前前台应用
        result = subprocess.run(
            ["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'],
            capture_output=True, text=True,
        )
        self._previous_app = result.stdout.strip() if result.returncode == 0 else None

        subprocess.run(
            ["osascript", "-e", f'tell application "{self._app_name}" to activate'],
            capture_output=True,
        )
        log.info("window_activated", app_name=self._app_name, previous_app=self._previous_app)

    def switch_back(self):
        """切回之前的前台应用（扫描/操作结束后调用）"""
        prev = getattr(self, "_previous_app", None)
        if prev:
            subprocess.run(
                ["osascript", "-e", f'tell application "{prev}" to activate'],
                capture_output=True,
            )
            log.info("switched_back", app_name=prev)

    def img_to_screen(self, img_x: int, img_y: int) -> tuple[int, int]:
        """
        截图像素坐标 → 屏幕逻辑坐标
        LLM 返回的坐标是截图像素级（Retina 2x），pyautogui 用逻辑坐标
        """
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        screen_x = int(self._window_info["x"] + img_x / self._retina_scale)
        screen_y = int(self._window_info["y"] + img_y / self._retina_scale)
        return screen_x, screen_y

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
            log.info("screenshot_deleted", path=str(f))

    def cleanup_candidate(self, candidate_id: str):
        """删除某候选人的所有截图"""
        candidate_dir = self._screenshots_dir / "candidates" / candidate_id
        if candidate_dir.exists():
            shutil.rmtree(candidate_dir)
            log.info("candidate_screenshots_deleted", candidate_id=candidate_id)

    def screenshot_to_round(self, round_dir: Path, page_num: int) -> str:
        """
        截图并保存到指定 round 目录，命名为 page_N.png
        返回完整路径
        """
        window = self.find_window()
        if window is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口，请确认客户端已打开")

        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionIncludingWindow,
            window["id"],
            Quartz.kCGWindowImageBoundsIgnoreFraming,
        )

        if image is None:
            raise RuntimeError("截图失败，请检查屏幕录制权限是否已授予")

        round_dir.mkdir(parents=True, exist_ok=True)
        save_path = round_dir / f"page_{page_num}.png"

        url = Quartz.CFURLCreateFromFileSystemRepresentation(
            None, str(save_path).encode(), len(str(save_path).encode()), False
        )
        dest = Quartz.CGImageDestinationCreateWithURL(url, "public.png", 1, None)
        Quartz.CGImageDestinationAddImage(dest, image, None)
        Quartz.CGImageDestinationFinalize(dest)

        log.info("screenshot_to_round", path=str(save_path), page=page_num)
        return str(save_path)

    def scroll_chat_list(self, direction: str = "down", amount: int = 5):
        """
        在 BOSS 聊天列表区域滚动
        需要先 activate_window()
        direction: "down" | "up"
        amount: 滚动量（scroll clicks）
        """
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        # 聊天列表在窗口左侧约 20% 位置，垂直居中
        list_x = int(self._window_info["x"] + self._window_info["width"] * 0.2)
        list_y = int(self._window_info["y"] + self._window_info["height"] * 0.5)

        pyautogui.moveTo(list_x, list_y)
        scroll_val = -amount if direction == "down" else amount
        pyautogui.scroll(scroll_val)

        log.info("scroll_chat_list", direction=direction, amount=amount, x=list_x, y=list_y)

    def scroll_chat_dialog(self, direction: str = "down", amount: int = 5):
        """
        在 BOSS 右侧对话区域滚动（查看历史消息）
        direction: "down" | "up"
        amount: 滚动量（scroll clicks）
        """
        if self._window_info is None:
            self.find_window()
        if self._window_info is None:
            raise RuntimeError(f"未找到 {self._app_name} 窗口")

        dialog_x = int(self._window_info["x"] + self._window_info["width"] * 0.65)
        dialog_y = int(self._window_info["y"] + self._window_info["height"] * 0.5)

        pyautogui.moveTo(dialog_x, dialog_y)
        scroll_val = -amount if direction == "down" else amount
        pyautogui.scroll(scroll_val)

        log.info("scroll_chat_dialog", direction=direction, amount=amount, x=dialog_x, y=dialog_y)
