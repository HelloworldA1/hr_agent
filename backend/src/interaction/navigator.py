import asyncio
import random

import pyautogui

from src.graph.runtime import push_heartbeat
from src.interaction.keyboard import HumanKeyboard
from src.interaction.mouse import HumanMouse
from src.perception.analyzer import ScreenAnalyzer
from src.perception.capture import DesktopCapture
from src.utils.config_loader import load_config
from src.utils.exceptions import RiskControlDetected
from src.utils.logger import get_logger

log = get_logger("interaction.navigator")


def _extract_name_from_ui_text(text: str) -> str:
    """从对话窗顶部的 OCR 文字中抽取候选人姓名。

    BOSS 直聘将姓名和状态挤在同一行显示，例如 '胡瀚森◎·在线' / '张三·男·在线'，
    OCR 会读成一整块。这里按已知分隔符（性别图标、间隔点、空格）切分，取第一段；
    若无分隔符，尝试去掉尾部的状态词（在线/离线/忙碌）。

    Note: `_verify_chat_target_ocr` 已改为直接用 `_name_match` 匹配目标名，本函数
    的清洗结果不再是 verify 路径的必要步骤，但保留供其它场景抽取纯姓名使用。
    """
    for sep in ("◎", "·", " "):
        if sep in text:
            head = text.split(sep, 1)[0].strip()
            if len(head) >= 2:
                return head
    for suffix in ("在线", "离线", "忙碌"):
        if text.endswith(suffix):
            head = text[:-len(suffix)].strip()
            if len(head) >= 2:
                return head
    return text.strip()


class BossNavigator:
    """BOSS 界面导航 — 组合截图、LLM 定位、鼠标键盘操作"""

    def __init__(
        self,
        capture: DesktopCapture,
        analyzer: ScreenAnalyzer,
        mouse: HumanMouse,
        keyboard: HumanKeyboard,
    ):
        self._capture = capture
        self._analyzer = analyzer
        self._mouse = mouse
        self._keyboard = keyboard
        self._config = load_config()
        # Windows 操作普遍较慢，所有 UI 操作后额外等待
        self._extra_delay = 2.0 if self._config.platform == "windows" else 0.0

    @staticmethod
    def _name_match(target: str, actual: str) -> bool:
        """宽松的名字验证匹配：去掉非中文字符后，任一方包含另一方至少2字连续片段"""
        import re as _re
        # 提取纯中文
        t = _re.sub(r'[^一-鿿]', '', target)
        a = _re.sub(r'[^一-鿿]', '', actual)
        if not t or not a:
            return False
        # 精确包含
        if t in a or a in t:
            return True
        # 至少2字连续匹配
        shorter, longer = (t, a) if len(t) <= len(a) else (a, t)
        for i in range(len(shorter) - 1):
            if shorter[i:i+2] in longer:
                return True
        return False

    async def _wait(self, seconds: float):
        """UI 操作后等待（自动叠加平台额外延时）"""
        await asyncio.sleep(seconds + self._extra_delay)

    async def _check_risk_control(self, screenshot_path: str | None = None):
        """检测风控页面，命中则抛出 RiskControlDetected"""
        if screenshot_path is None:
            screenshot_path = self._capture.screenshot("detect")
        is_risk = await self._analyzer.detect_risk_control(screenshot_path)
        if is_risk:
            raise RiskControlDetected("BOSS 直聘触发安全验证")

    async def reset_to_unread(self):
        """
        重置列表：点「全部」→ 等待 → 点「未读」
        坐标从 config 读取（已固定），用 img_to_screen 转换后点击
        """
        positions = self._config.screen.button_positions
        if positions is None:
            raise RuntimeError("settings.yaml 中未配置 screen.button_positions")

        self._capture.activate_window()
        await self._wait(0.3)

        # 点「全部」
        all_x, all_y = self._capture.img_to_screen(
            positions.all_button.img_x, positions.all_button.img_y
        )
        self._mouse.click_at(all_x, all_y)
        await self._wait(0.5)

        # 点「未读」
        unread_x, unread_y = self._capture.img_to_screen(
            positions.unread_button.img_x, positions.unread_button.img_y
        )
        self._mouse.click_at(unread_x, unread_y)
        await self._wait(0.5)

        # 风控检测
        await self._check_risk_control()

        log.info("reset_to_unread_done")

    async def click_candidate(self, name: str) -> tuple[str, str | None]:
        """
        在未读列表中通过滚动查找候选人并点击。
        使用 OCR 识别名字+坐标，找到后点击并验证。
        返回 ("ok", None) / ("defer", None) / ("defer", 误点人名)
        """
        from src.perception.ocr import ocr_screenshot_with_boxes

        max_scrolls = 10
        max_retries = 2
        misclicked_name = None

        for attempt in range(max_retries + 1):
            for scroll_attempt in range(max_scrolls):
                screenshot_path = self._capture.screenshot("detect")
                await self._check_risk_control(screenshot_path)

                ocr_items = ocr_screenshot_with_boxes(screenshot_path)
                # 在左侧列表区域查找目标名字
                from PIL import Image
                img = Image.open(screenshot_path)
                list_x_max = int(img.width * 0.35)

                found = False
                is_end = False
                for item in ocr_items:
                    if "没有更多" in item["text"]:
                        is_end = True
                    if item["center_x"] > list_x_max:
                        continue
                    if name in item["text"]:
                        screen_x, screen_y = self._capture.img_to_screen(item["center_x"], item["center_y"])
                        # 坐标保护：跳过明显异常的坐标
                        if screen_x < 10 or screen_y < 10 or screen_x > 3000 or screen_y > 2000:
                            log.warning("click_candidate_bad_coords", name=name, screen_x=screen_x, screen_y=screen_y)
                            continue
                        self._mouse.click_at(screen_x, screen_y)
                        # 等对话窗口加载完成后再截图验证；旧值 0.8s 在部分场景下不足以让
                        # BOSS 的 chat 面板 render 出候选人姓名，导致 OCR 空转触发重试。
                        await self._wait(1.5)

                        # 验证：LLM 视觉判断（宽松匹配，能容忍图标干扰）
                        verify_path = self._capture.screenshot("detect")
                        verify_result = await self._analyzer.verify_chat_target_lenient(verify_path, name)
                        from src.api.ws import broadcast_log as _bl
                        await _bl("info", f"[{name}] 验证对话对象: LLM={verify_result}, 目标=\"{name}\"")
                        if verify_result in ("match", "unsure"):
                            # unsure 也放行：宁可少数场景处理错人，也不因看不清卡死流程
                            pacing = self._config.pacing
                            delay = random.uniform(pacing.chat_view_delay_min, pacing.chat_view_delay_max)
                            await self._wait(delay)
                            log.info("click_candidate_ok", name=name, scroll=scroll_attempt, verified=verify_result)
                            return ("ok", None)

                        # not_match：明确点错了
                        log.warning("click_candidate_mismatch", target=name, verify=verify_result, attempt=attempt + 1)
                        await _bl("warning", f"[{name}] LLM 判定为不匹配（点错人），重试中...")
                        # LLM 只回 match/not_match/unsure，不告诉我们点到了谁，misclicked_name 保持 None
                        if attempt < max_retries:
                            await self.reset_to_unread()
                            await self._wait(0.3)
                        found = True
                        break

                if found:
                    break

                if is_end:
                    log.info("click_candidate_end", name=name)
                    return ("defer", None)

                self._capture.scroll_chat_list("down", amount=13)
                await self._wait(0.6)

        log.info("click_candidate_defer_after_retries", name=name, misclicked=misclicked_name)
        return ("defer", misclicked_name)

    async def _verify_chat_target_ocr(self, screenshot_path: str, target: str) -> str:
        """在对话窗顶部区域用 OCR 查找与 `target` 姓名匹配的文字块。

        与旧实现的区别：不再"猜哪个是姓名"（按 box 高度排序），而是**遍历右上角所有
        OCR 块，用 `_name_match` 直接匹配目标**。任何一块匹配即返回其原始文字。

        Returns:
            匹配到的 OCR 原始文本（含状态尾缀），供上层日志使用；
            未匹配返回 "" —— 上层的 `_name_match(target, "")` 会失败，触发原有重试逻辑。
        """
        from src.perception.ocr import ocr_screenshot_with_boxes
        from PIL import Image

        ocr_items = ocr_screenshot_with_boxes(screenshot_path)
        img = Image.open(screenshot_path)
        # 右侧区域：x > 35% 宽度（避免匹配左侧候选人列表里的目标名）
        # 顶部区域：y < 20% 高度（避免匹配对话内容里出现的姓名字样）
        right_x_min = int(img.width * 0.35)
        top_y_max = int(img.height * 0.20)

        # 用于诊断：所有落在右上角区域的 OCR 文字块（未匹配时全部输出到日志）
        right_top_texts: list[str] = []
        for item in ocr_items:
            if item["center_x"] > right_x_min and item["center_y"] < top_y_max:
                text = item["text"].strip()
                if not text:
                    continue
                right_top_texts.append(text)
                if self._name_match(target, text):
                    log.info("verify_chat_target_matched", target=target, ocr_text=text)
                    return text

        # 严格搜索没命中 —— 转储更多信息帮助诊断 OCR 是"漏检"还是"位置偏移"
        # 1) 全屏所有 OCR 文字（截断长度避免刷屏）
        all_texts_preview = [item["text"].strip() for item in ocr_items if item["text"].strip()][:60]
        # 2) 目标名是否出现在任何 OCR 块里（若是，说明 y<20% 边界卡住了名字）
        target_seen_anywhere = any(
            self._name_match(target, item["text"].strip()) for item in ocr_items
        )
        log.warning(
            "verify_chat_target_not_matched",
            target=target,
            total_ocr_items=len(ocr_items),
            right_top_texts=right_top_texts,
            target_seen_anywhere=target_seen_anywhere,
            all_texts_preview=all_texts_preview,
            screenshot=screenshot_path,
        )
        return ""

    # async def click_candidate_llm(self, name: str) -> tuple[str, str | None]:
    #     """
    #     [原始 LLM 版本] 在未读列表中通过滚动查找候选人并点击。
    #     使用 LLM 返回名字+坐标，找到后点击并验证。
    #     返回 ("ok", None) / ("defer", None) / ("defer", 误点人名)
    #     """
    #     max_scrolls = 10
    #     max_retries = 2
    #     misclicked_name = None
    #
    #     for attempt in range(max_retries + 1):
    #         for scroll_attempt in range(max_scrolls):
    #             coord_path = self._capture.screenshot_for_coord("detect")
    #             await self._check_risk_control(coord_path)
    #             result = await self._analyzer.scan_all_list(coord_path)
    #
    #             candidates = result.get("candidates", [])
    #             is_end = result.get("is_end", False)
    #
    #             for c in candidates:
    #                 c_name = c.get("name", "")
    #                 if c_name.startswith(name) or name in c_name:
    #                     llm_x, llm_y = c["x"], c["y"]
    #                     screen_x, screen_y = self._capture.llm_to_screen(llm_x, llm_y)
    #                     self._mouse.click_at(screen_x, screen_y)
    #                     await self._wait(0.8)
    #
    #                     verify_path = self._capture.screenshot("detect")
    #                     actual_name = await self._analyzer.verify_chat_target(verify_path)
    #                     if name in actual_name or actual_name in name:
    #                         pacing = self._config.pacing
    #                         delay = random.uniform(pacing.chat_view_delay_min, pacing.chat_view_delay_max)
    #                         await self._wait(delay)
    #                         log.info("click_candidate_ok", name=name, scroll=scroll_attempt, verified=actual_name)
    #                         return ("ok", None)
    #
    #                     log.warning("click_candidate_mismatch", target=name, actual=actual_name, attempt=attempt + 1)
    #                     misclicked_name = actual_name
    #                     if attempt < max_retries:
    #                         await self.reset_to_unread()
    #                         await self._wait(0.3)
    #                     break
    #             else:
    #                 if is_end:
    #                     log.info("click_candidate_end", name=name)
    #                     return ("defer", None)
    #                 self._capture.scroll_chat_list("down", amount=13)
    #                 await self._wait(0.6)
    #                 continue
    #             break
    #
    #     log.info("click_candidate_defer_after_retries", name=name, misclicked=misclicked_name)
    #     return ("defer", misclicked_name)

    async def send_message(self, text: str):
        """
        在当前已打开的对话中发送消息
        使用预设输入框坐标 → 点击 → 输入文字 → 回车发送
        """
        input_box = self._config.screen.input_box
        if input_box is None:
            raise RuntimeError("settings.yaml 中未配置 screen.input_box")

        screen_x, screen_y = self._capture.img_to_screen(input_box.img_x, input_box.img_y)
        self._mouse.click_at(screen_x, screen_y)

        pacing = self._config.pacing
        delay = random.uniform(pacing.type_delay_min, pacing.type_delay_max)
        await self._wait(delay)

        self._keyboard.type_text(text)
        await self._wait(0.2)
        self._keyboard.press_enter()

        log.info("send_message_done", text_len=len(text))

    async def click_all_only(self):
        """只点「全部」按钮（不点未读），用于切换到全部列表"""
        positions = self._config.screen.button_positions
        if positions is None:
            raise RuntimeError("settings.yaml 中未配置 screen.button_positions")

        all_x, all_y = self._capture.img_to_screen(
            positions.all_button.img_x, positions.all_button.img_y
        )
        self._mouse.click_at(all_x, all_y)
        await self._wait(0.5)
        log.info("click_all_only_done")

    async def click_candidate_in_all(self, name: str) -> str:
        """
        在「全部」列表中通过滚动查找候选人并点击。
        使用 OCR 识别名字+坐标，找到后点击并验证。
        返回 "ok" / "defer"
        """
        from src.perception.ocr import ocr_screenshot_with_boxes

        self._capture.activate_window()
        await self._wait(0.3)
        await self.click_all_only()

        max_scrolls = 10
        for scroll_attempt in range(max_scrolls):
            screenshot_path = self._capture.screenshot("detect")
            await self._check_risk_control(screenshot_path)

            ocr_items = ocr_screenshot_with_boxes(screenshot_path)
            from PIL import Image
            img = Image.open(screenshot_path)
            list_x_max = int(img.width * 0.35)

            is_end = False
            found = False
            for item in ocr_items:
                if "没有更多" in item["text"]:
                    is_end = True
                if item["center_x"] > list_x_max:
                    continue
                if name in item["text"]:
                    screen_x, screen_y = self._capture.img_to_screen(item["center_x"], item["center_y"])
                    # 坐标保护：跳过明显异常的坐标
                    if screen_x < 10 or screen_y < 10 or screen_x > 3000 or screen_y > 2000:
                        log.warning("click_candidate_in_all_bad_coords", name=name, screen_x=screen_x, screen_y=screen_y)
                        continue
                    self._mouse.click_at(screen_x, screen_y)
                    # 与 click_candidate 保持一致：等对话窗口渲染完成
                    await self._wait(1.5)

                    # 验证：LLM 视觉判断（宽松匹配）
                    verify_path = self._capture.screenshot("detect")
                    verify_result = await self._analyzer.verify_chat_target_lenient(verify_path, name)
                    if verify_result in ("match", "unsure"):
                        pacing = self._config.pacing
                        delay = random.uniform(pacing.chat_view_delay_min, pacing.chat_view_delay_max)
                        await self._wait(delay)
                        log.info("click_candidate_in_all_ok", name=name, scroll=scroll_attempt, verified=verify_result)
                        return "ok"

                    log.warning("click_candidate_in_all_mismatch", target=name, verify=verify_result)
                    await self.click_all_only()
                    found = True
                    break

            if found:
                continue

            if is_end:
                log.info("click_candidate_in_all_end", name=name)
                return "defer"

            self._capture.scroll_chat_list("down", amount=10)
            await self._wait(0.6)

        log.info("click_candidate_in_all_max_scroll", name=name)
        return "defer"

    # async def click_candidate_in_all_llm(self, name: str) -> str:
    #     """
    #     [原始 LLM 版本] 在「全部」列表中通过滚动查找候选人并点击。
    #     使用 LLM 返回名字+坐标，找到后点击并验证。
    #     返回 "ok" / "defer"
    #     """
    #     self._capture.activate_window()
    #     await self._wait(0.3)
    #     await self.click_all_only()
    #
    #     max_scrolls = 10
    #     for scroll_attempt in range(max_scrolls):
    #         coord_path = self._capture.screenshot_for_coord("detect")
    #         await self._check_risk_control(coord_path)
    #         result = await self._analyzer.scan_all_list(coord_path)
    #
    #         candidates = result.get("candidates", [])
    #         is_end = result.get("is_end", False)
    #
    #         # 在前7条中查找目标
    #         for idx, c in enumerate(candidates[:7]):
    #             c_name = c.get("name", "")
    #             if c_name.startswith(name) or name in c_name:
    #                 llm_x, llm_y = c["x"], c["y"]
    #                 screen_x, screen_y = self._capture.llm_to_screen(llm_x, llm_y)
    #                 self._mouse.click_at(screen_x, screen_y)
    #                 await self._wait(0.8)
    #
    #                 # 验证
    #                 verify_path = self._capture.screenshot("detect")
    #                 actual_name = await self._analyzer.verify_chat_target(verify_path)
    #                 if name in actual_name or actual_name in name:
    #                     pacing = self._config.pacing
    #                     delay = random.uniform(pacing.chat_view_delay_min, pacing.chat_view_delay_max)
    #                     await self._wait(delay)
    #                     log.info("click_candidate_in_all_ok", name=name, scroll=scroll_attempt)
    #                     return "ok"
    #
    #                 log.warning("click_candidate_in_all_mismatch", target=name, actual=actual_name)
    #                 # 验证失败，重新点全部再试
    #                 await self.click_all_only()
    #                 break
    #
    #         if is_end:
    #             log.info("click_candidate_in_all_end", name=name)
    #             return "defer"
    #
    #         # 向下滚动
    #         self._capture.scroll_chat_list("down", amount=10)
    #         await self._wait(0.6)
    #
    #     log.info("click_candidate_in_all_max_scroll", name=name)
    #     return "defer"

    async def click_consent_button(self) -> bool:
        """
        定位并点击简历接收「同意」按钮。
        使用 1280×716 缩略图让 LLM 定位坐标，再通过 llm_to_screen 转换点击。
        返回 True（成功点击）/ False（未找到）
        """
        coord_path = self._capture.screenshot_for_coord("detect")
        await self._check_risk_control(coord_path)
        result = await self._analyzer.locate_consent_button(coord_path)

        x = result.get("x")
        y = result.get("y")
        if x is None or y is None:
            log.warning("click_consent_button_not_found")
            return False

        screen_x, screen_y = self._capture.llm_to_screen(x, y)
        self._mouse.click_at(screen_x, screen_y)
        log.info("click_consent_button_done", llm_x=x, llm_y=y, screen_x=screen_x, screen_y=screen_y)
        return True

    async def check_resume_in_chat(self) -> dict:
        """
        截图当前对话，判断是否有 PDF 附件
        返回: {"has_resume": bool, "file_name": str|None}
        """
        path = self._capture.screenshot("detect")
        result = await self._analyzer.check_resume(path)
        log.info("check_resume_in_chat", result=result)
        return result

    async def click_pdf_download_icon(self) -> bool:
        """
        定位并点击 PDF 简历卡片的下载图标。
        使用 1280×716 缩略图让 LLM 定位坐标，再通过 llm_to_screen 转换点击。
        返回 True（成功点击）/ False（未找到）
        """
        coord_path = self._capture.screenshot_for_coord("detect")
        await self._check_risk_control(coord_path)
        result = await self._analyzer.locate_pdf_download_icon(coord_path)

        x = result.get("x")
        y = result.get("y")
        if x is None or y is None:
            log.warning("click_pdf_download_icon_not_found")
            return False

        screen_x, screen_y = self._capture.llm_to_screen(x, y)
        self._mouse.click_at(screen_x, screen_y)
        log.info("click_pdf_download_icon_done", llm_x=x, llm_y=y, screen_x=screen_x, screen_y=screen_y)
        return True

    async def confirm_save_dialog(self) -> bool:
        """
        确认下载保存对话框。
        macOS: AppleScript 点击存储按钮
        Windows: 查找系统对话框并点击保存按钮
        """
        from src.utils.config_loader import load_config
        config = load_config()

        if config.platform == "windows":
            return await self._confirm_save_dialog_windows()
        else:
            return await self._confirm_save_dialog_macos()

    async def _confirm_save_dialog_macos(self) -> bool:
        """macOS: AppleScript 点击存储按钮"""
        import subprocess
        script = '''
        tell application "System Events"
            tell process "BOSS直聘"
                set frontmost to true
                delay 0.5
                click button "存储" of sheet 1 of window 1
            end tell
        end tell
        '''
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            log.info("confirm_save_dialog_done", method="applescript")
            return True
        log.warning("confirm_save_dialog_applescript_failed", stderr=result.stderr.strip())
        self._keyboard.press_enter()
        log.info("confirm_save_dialog_done", method="enter_fallback")
        return True

    async def _confirm_save_dialog_windows(self) -> bool:
        """Windows: 查找下载保存对话框并点击保存按钮

        实测发现：
        - BOSS 直聘的下载对话框标题多为"下载"（不是"另存为"）
        - 对话框刚出现时控件树还没渲染完，FindWindowEx 找不到"保存"按钮 → 会走 Alt+S 分支
        - 单次 SetForegroundWindow + 0.3s + hotkey("alt","s") 在有些机器上焦点没稳，Alt+S 被吞
        - 用 keyDown / keyUp 分开发送、间隔充足，比 hotkey 更可靠
        """
        import time

        try:
            import win32gui
            import win32con
            import win32api
        except ImportError:
            # 无 pywin32，用键盘 Alt+S 快捷键触发保存
            import pyautogui
            time.sleep(0.5)
            self._press_alt_s_reliable()
            log.info("confirm_save_dialog_done", method="alt_s_fallback")
            return True

        # 多种方式查找保存对话框
        for attempt in range(30):
            # 方式1: 按标题查找（BOSS 下载对话框标题为"下载"）
            hwnd = win32gui.FindWindow(None, "下载")
            # 方式2: 标准对话框类
            if not hwnd:
                hwnd = win32gui.FindWindow("#32770", None)
            # 方式3: 另存为标题
            if not hwnd:
                hwnd = win32gui.FindWindow(None, "另存为")

            if hwnd:
                # 给对话框一点时间完成控件渲染，避免立刻 FindWindowEx 找不到按钮
                await asyncio.sleep(0.5)

                # 尝试多种按钮名称
                save_btn = None
                for btn_text in ["保存(&S)", "保存(S)", "Save", "保存"]:
                    save_btn = win32gui.FindWindowEx(hwnd, 0, "Button", btn_text)
                    if save_btn:
                        break

                if save_btn:
                    win32gui.SendMessage(save_btn, win32con.BM_CLICK, 0, 0)
                    log.info("confirm_save_dialog_done", method="win32_button_click")
                    return True

                # 按钮没找到，用 Alt+S 快捷键（可靠版）
                win32gui.SetForegroundWindow(hwnd)
                await asyncio.sleep(0.6)  # 从 0.3s 拉长到 0.6s，让焦点稳定
                self._press_alt_s_reliable()
                log.info("confirm_save_dialog_done", method="alt_s_in_dialog")
                return True

            await asyncio.sleep(0.3)  # polling interval, no extra delay

        # 所有方法失败，最后尝试 Alt+S
        self._press_alt_s_reliable()
        log.info("confirm_save_dialog_done", method="alt_s_last_resort")
        return True

    @staticmethod
    def _press_alt_s_reliable():
        """可靠版 Alt+S：分开 keyDown / keyUp，间隔充足，避免被吞。

        `pyautogui.hotkey("alt","s")` 在某些机器上（尤其对话框刚获得焦点时）会因为
        按键事件间隔太短被 Windows 消息泵吞掉。用 keyDown/keyUp 手动控制间隔更稳。
        """
        import time
        import pyautogui
        pyautogui.keyDown("alt")
        time.sleep(0.08)
        pyautogui.keyDown("s")
        time.sleep(0.08)
        pyautogui.keyUp("s")
        time.sleep(0.05)
        pyautogui.keyUp("alt")

    async def click_not_suitable_button(self) -> bool:
        """
        点击对话右上角「不合适」按钮。
        先移动到按钮上悬浮（触发原因弹窗出现），等待 1 秒后再点击。
        返回 True（已点击）
        """
        self._capture.activate_window()
        await self._wait(0.3)
        pacing = self._config.pacing
        delay = random.uniform(pacing.chat_view_delay_min, pacing.chat_view_delay_max)
        await self._wait(delay)
        pos = self._config.screen.not_suitable_button
        screen_x, screen_y = self._capture.img_to_screen(pos.img_x, pos.img_y)
        self._mouse.move_to(screen_x, screen_y)
        await self._wait(1.0)
        pyautogui.click()
        await self._wait(random.uniform(0.5, 1.0))
        log.info("click_not_suitable_button_done", img_x=pos.img_x, img_y=pos.img_y, screen_x=screen_x, screen_y=screen_y)
        return True

    async def refresh_page(self):
        """
        右键点击对话区域空白处弹出菜单，再点击刷新选项，清除当前对话占位。
        通过截图检测红框区域内的白色像素来确定右键位置，避免点到消息气泡。
        刷新按钮位于右键位置 + (60, 200)（mouse_tracker img 坐标偏移）。
        """
        from PIL import Image
        import numpy as np

        self._capture.activate_window()
        await self._wait(0.3)

        # 截图并检测白色区域
        screenshot_path = self._capture.screenshot("detect")
        img = Image.open(screenshot_path).convert("RGB")
        pixels = np.array(img)

        # 有效右键区域（mouse_tracker 实测的 img 2x 像素坐标，可直接用于截图数组索引）
        region_cfg = self._config.screen.refresh_region
        region_x_min, region_y_min = region_cfg.x_min, region_cfg.y_min
        region_x_max, region_y_max = region_cfg.x_max, region_cfg.y_max

        # 在区域内找白色像素（RGB 三通道都 >= 250）
        region = pixels[region_y_min:region_y_max, region_x_min:region_x_max]
        white_mask = np.all(region >= 250, axis=2)
        white_coords = np.argwhere(white_mask)

        if len(white_coords) > 0:
            # 优先选左侧 1/3 区域的白色点（避免点到右侧消息气泡）
            region_width = region_x_max - region_x_min
            left_third = region_width // 3
            left_mask = white_coords[:, 1] < left_third
            left_coords = white_coords[left_mask]

            if len(left_coords) > 0:
                idx = random.randint(0, len(left_coords) - 1)
                rel_y, rel_x = left_coords[idx]
            else:
                idx = random.randint(0, len(white_coords) - 1)
                rel_y, rel_x = white_coords[idx]

            img_x = region_x_min + int(rel_x)
            img_y = region_y_min + int(rel_y)
        else:
            # fallback：区域中心
            img_x = (region_x_min + region_x_max) // 2
            img_y = (region_y_min + region_y_max) // 2
            log.warning("refresh_page_no_white_pixel_found, using center fallback")

        # 右键点击白色位置
        rx, ry = self._capture.img_to_screen(img_x, img_y)
        self._mouse.right_click_at(rx, ry)
        await self._wait(random.uniform(0.5, 0.8))

        # 刷新按钮 = 右键坐标 + offset（img 坐标偏移）
        offset_cfg = self._config.screen.refresh_menu_offset
        refresh_img_x = img_x + offset_cfg.dx
        refresh_img_y = img_y + offset_cfg.dy
        cx, cy = self._capture.img_to_screen(refresh_img_x, refresh_img_y)
        self._mouse.click_at(cx, cy)
        # 刷新操作 Windows 上加载较慢，额外多等
        refresh_wait = random.uniform(7.0, 8.0)
        if self._config.platform == "windows":
            refresh_wait += 5.0
        await self._wait(refresh_wait)

        # 验证刷新是否成功（对话区域应显示"未选中联系人"）
        verify_path = self._capture.screenshot("detect")
        from src.perception.ocr import ocr_screenshot
        ocr_text = ocr_screenshot(verify_path)
        refresh_ok = "未选中联系人" in ocr_text
        if not refresh_ok:
            log.warning("refresh_page_verify_failed, retrying")
            # 重试一次完整刷新
            self._capture.activate_window()
            await self._wait(0.3)
            screenshot_path2 = self._capture.screenshot("detect")
            img2 = Image.open(screenshot_path2).convert("RGB")
            pixels2 = np.array(img2)
            region2 = pixels2[region_y_min:region_y_max, region_x_min:region_x_max]
            white_mask2 = np.all(region2 >= 250, axis=2)
            white_coords2 = np.argwhere(white_mask2)
            if len(white_coords2) > 0:
                region_width2 = region_x_max - region_x_min
                left_third2 = region_width2 // 3
                left_mask2 = white_coords2[:, 1] < left_third2
                left_coords2 = white_coords2[left_mask2]
                if len(left_coords2) > 0:
                    idx2 = random.randint(0, len(left_coords2) - 1)
                    rel_y2, rel_x2 = left_coords2[idx2]
                else:
                    idx2 = random.randint(0, len(white_coords2) - 1)
                    rel_y2, rel_x2 = white_coords2[idx2]
                img_x2 = region_x_min + int(rel_x2)
                img_y2 = region_y_min + int(rel_y2)
            else:
                img_x2 = (region_x_min + region_x_max) // 2
                img_y2 = (region_y_min + region_y_max) // 2
            rx2, ry2 = self._capture.img_to_screen(img_x2, img_y2)
            self._mouse.right_click_at(rx2, ry2)
            await self._wait(random.uniform(0.5, 0.8))
            refresh_img_x2 = img_x2 + offset_cfg.dx
            refresh_img_y2 = img_y2 + offset_cfg.dy
            cx2, cy2 = self._capture.img_to_screen(refresh_img_x2, refresh_img_y2)
            self._mouse.click_at(cx2, cy2)
            await self._wait(refresh_wait)
            log.info("refresh_page_retry_done")
        else:
            log.info("refresh_page_done")

    async def send_interview_card(self, date: str, start_time: str, end_time: str,
                                  check_reinvite_card: bool = True,
                                  dry_run: bool = False,
                                  desired_mode: str = "offline"):
        """
        通过 BOSS "约面试"按钮发送面试邀请卡片。
        date: "2026-07-05"
        start_time: "14:00"
        end_time: "15:00"
        check_reinvite_card: 是否检查"面试已取消"卡片并点重新邀约。调用方若已确认对话
            中无取消标记，可传 False 跳过这次 LLM 视觉调用。
        dry_run: 测试用。True 时走完 Step 8（选完时间）后立即返回，
            不点发送按钮、不做 Step 11 验证，避免测试时真的发出面试卡片。
        desired_mode: 'offline' | 'online'  【新增 · 2026-07-20】
            面试形式。Step 2.5 会无条件点击对应的单选按钮：
              - 若坐标未在 settings.yaml 中配置（img_x/img_y 均为 0），跳过并 warn
              - 若已配置但 BOSS 侧已经选中，点击也无副作用（radio 幂等）
        """
        from datetime import datetime

        target_date = datetime.strptime(date, "%Y-%m-%d")
        target_month = target_date.strftime("%Y-%m")
        target_day = str(target_date.day)

        # Step 1: 点击"约面试"按钮（先移动悬浮再点击，提高触发率）
        self._capture.activate_window()
        await self._wait(0.3)
        interview_pos = self._config.screen.interview_button
        btn_x, btn_y = self._capture.img_to_screen(interview_pos.img_x, interview_pos.img_y)
        self._mouse.move_to(btn_x, btn_y)
        await self._wait(1.0)
        pyautogui.click()
        await self._wait(random.uniform(1.0, 1.5))
        log.info("send_interview_card_step1_click_button")
        push_heartbeat()

        # Step 1.5: 检查是否弹出"面试已取消"卡片，需要点"重新邀约"
        # 仅当调用方提示对话历史中出现过取消/重新邀约标记时才执行（省一次 LLM 调用）
        if check_reinvite_card:
            reinvite_path = self._capture.screenshot_for_coord("detect")
            reinvite_info = await self._analyzer.check_reinvite(reinvite_path)
            push_heartbeat()
            if reinvite_info.get("found"):
                rx, ry = self._capture.llm_to_screen(reinvite_info["x"], reinvite_info["y"])
                self._mouse.click_at(rx, ry)
                await self._wait(random.uniform(1.0, 1.5))
                log.info("send_interview_card_step1_5_reinvite_clicked")
        else:
            log.info("send_interview_card_step1_5_reinvite_skipped")

        # Step 2: 截图定位弹窗元素
        coord_path = self._capture.screenshot_for_coord("detect")
        dialog_info = await self._analyzer.locate_interview_dialog(coord_path)
        push_heartbeat()
        date_input = dialog_info["date_input"]
        time_input = dialog_info["time_input"]
        send_button = dialog_info["send_button"]

        # Step 2.5: 【新增 · 2026-07-20】按 desired_mode 点击对应的「面试类型」单选按钮
        # 无条件点击：BOSS 已选中的话点了也无副作用（radio 幂等）；不同则切换
        # 若坐标未配置（img_x/img_y 均为 0），跳过并 warn —— 走 BOSS 当前默认，不熔断
        mode_key = "interview_mode_online_radio" if desired_mode == "online" else "interview_mode_offline_radio"
        mode_pos = getattr(self._config.screen, mode_key, None)
        if mode_pos is None or (mode_pos.img_x == 0 and mode_pos.img_y == 0):
            log.warning(
                "send_interview_card_step2_5_mode_coord_missing",
                desired=desired_mode,
                hint="请在前端「设置 > 屏幕坐标」中配置该按钮位置",
            )
        else:
            mx, my = self._capture.img_to_screen(mode_pos.img_x, mode_pos.img_y)
            self._mouse.click_at(mx, my)
            await self._wait(0.8)  # 等表单 UI 更新（线下↔线上时第 3 行地址/平台字段会切换）
            log.info("send_interview_card_step2_5_mode_clicked", desired=desired_mode, x=mx, y=my)
        push_heartbeat()

        # Step 3: 点击日期输入框
        dx, dy = self._capture.llm_to_screen(date_input["x"], date_input["y"])
        self._mouse.click_at(dx, dy)
        await self._wait(random.uniform(0.8, 1.2))
        log.info("send_interview_card_step3_click_date_input")
        push_heartbeat()

        # Step 4: 日历选日期
        max_month_clicks = 3
        date_selected = False  # 显式追踪是否成功点了日期
        for _ in range(max_month_clicks):
            coord_path = self._capture.screenshot_for_coord("detect")
            cal_info = await self._analyzer.locate_calendar_date(coord_path, target_day)
            push_heartbeat()
            current_month = cal_info.get("current_month", "")

            if current_month == target_month:
                # 当前月份匹配，点击目标日期
                target_day_info = cal_info["target_day"]
                if target_day_info.get("found"):
                    tdx, tdy = self._capture.llm_to_screen(target_day_info["x"], target_day_info["y"])
                    self._mouse.click_at(tdx, tdy)
                    await self._wait(random.uniform(0.5, 0.8))
                    log.info("send_interview_card_step4_date_selected", date=date)
                    date_selected = True
                    break
                else:
                    log.warning("send_interview_card_target_day_not_found", day=target_day)
                    raise RuntimeError(
                        f"面试卡片-日历定位失败：目标月份已到 {target_month}，但未找到日期 {target_day}"
                    )
            else:
                # 需要翻到下个月
                arrow = cal_info["next_month_arrow"]
                ax, ay = self._capture.llm_to_screen(arrow["x"], arrow["y"])
                self._mouse.click_at(ax, ay)
                await self._wait(random.uniform(0.5, 0.8))
                log.info("send_interview_card_step4_next_month", current=current_month, target=target_month)

        if not date_selected:
            # 翻页 max_month_clicks 次仍未到达目标月份
            log.warning("send_interview_card_target_month_not_reached", target=target_month)
            raise RuntimeError(
                f"面试卡片-日历定位失败：连续翻页 {max_month_clicks} 次仍未到达目标月份 {target_month}"
            )

        # Step 5: 点击时间输入框（复用 Step 2 缓存的坐标，无需重新 LLM 定位）
        await self._wait(0.3)
        tx, ty = self._capture.llm_to_screen(time_input["x"], time_input["y"])
        self._mouse.click_at(tx, ty)
        await self._wait(random.uniform(0.8, 1.2))
        log.info("send_interview_card_step5_click_time_input")

        # Step 6: 点击"宽松时间"标签
        coord_path = self._capture.screenshot_for_coord("detect")
        picker_info = await self._analyzer.locate_time_picker(coord_path, "左", start_time)
        push_heartbeat()
        loose_tab = picker_info.get("loose_time_tab", {})
        if loose_tab.get("found"):
            ltx, lty = self._capture.llm_to_screen(loose_tab["x"], loose_tab["y"])
            self._mouse.click_at(ltx, lty)
            await self._wait(random.uniform(0.5, 0.8))
            log.info("send_interview_card_step6_click_loose_time")
            # 重新截图
            coord_path = self._capture.screenshot_for_coord("detect")
            picker_info = await self._analyzer.locate_time_picker(coord_path, "左", start_time)
            push_heartbeat()

        # Step 7: 选择起始时间（左列）
        max_scroll_attempts = 15
        # Windows 时间选择器内的滚动量需要放大
        _picker_scroll = -160 if self._config.platform == "windows" else -5
        _picker_scroll_small = -70 if self._config.platform == "windows" else -2
        for scroll_i in range(max_scroll_attempts):
            target_time_info = picker_info.get("target_time", {})
            col_center = picker_info.get("column_center", {})
            if target_time_info.get("found") and col_center:
                # 目标在列底部边缘（低于中心超过50px）时先滚动居中再点
                dist_y = target_time_info["y"] - col_center["y"]
                if dist_y > 50:
                    ccx, ccy = self._capture.llm_to_screen(col_center["x"], col_center["y"])
                    pyautogui.moveTo(ccx, ccy)
                    await self._wait(0.3)
                    pyautogui.scroll(_picker_scroll_small, x=ccx, y=ccy)
                    await self._wait(0.5)
                    coord_path = self._capture.screenshot_for_coord("detect")
                    picker_info = await self._analyzer.locate_time_picker(coord_path, "左", start_time)
                    push_heartbeat()
                    continue
                stx, sty = self._capture.llm_to_screen(target_time_info["x"], target_time_info["y"])
                self._mouse.click_at(stx, sty)
                await self._wait(random.uniform(0.5, 0.8))
                log.info("send_interview_card_step7_start_time_selected", time=start_time)
                break
            elif target_time_info.get("found"):
                stx, sty = self._capture.llm_to_screen(target_time_info["x"], target_time_info["y"])
                self._mouse.click_at(stx, sty)
                await self._wait(random.uniform(0.5, 0.8))
                log.info("send_interview_card_step7_start_time_selected", time=start_time)
                break
            else:
                # 目标不可见，鼠标移到左列中心再滚动
                if col_center:
                    ccx, ccy = self._capture.llm_to_screen(col_center["x"], col_center["y"])
                    pyautogui.moveTo(ccx, ccy)
                    await self._wait(0.3)
                    pyautogui.scroll(_picker_scroll, x=ccx, y=ccy)
                else:
                    self._capture.scroll_chat_dialog("down", amount=3)
                await self._wait(0.5)
                coord_path = self._capture.screenshot_for_coord("detect")
                picker_info = await self._analyzer.locate_time_picker(coord_path, "左", start_time)
                push_heartbeat()
        else:
            log.warning("send_interview_card_start_time_not_found", time=start_time)
            raise RuntimeError(
                f"面试卡片-起始时间定位失败：滚动 {max_scroll_attempts} 次仍未找到 {start_time}"
            )

        # Step 8: 选择结束时间（右列）
        await self._wait(random.uniform(0.5, 0.8))
        coord_path = self._capture.screenshot_for_coord("detect")
        picker_info_r = await self._analyzer.locate_time_picker(coord_path, "右", end_time)
        push_heartbeat()

        for scroll_i in range(max_scroll_attempts):
            target_time_r = picker_info_r.get("target_time", {})
            col_center_r = picker_info_r.get("column_center", {})
            if target_time_r.get("found") and col_center_r:
                dist_y = target_time_r["y"] - col_center_r["y"]
                if dist_y > 50:
                    ccx, ccy = self._capture.llm_to_screen(col_center_r["x"], col_center_r["y"])
                    pyautogui.moveTo(ccx, ccy)
                    await self._wait(0.3)
                    pyautogui.scroll(_picker_scroll_small, x=ccx, y=ccy)
                    await self._wait(0.5)
                    coord_path = self._capture.screenshot_for_coord("detect")
                    picker_info_r = await self._analyzer.locate_time_picker(coord_path, "右", end_time)
                    push_heartbeat()
                    continue
                etx, ety = self._capture.llm_to_screen(target_time_r["x"], target_time_r["y"])
                self._mouse.click_at(etx, ety)
                await self._wait(random.uniform(0.5, 0.8))
                log.info("send_interview_card_step8_end_time_selected", time=end_time)
                break
            elif target_time_r.get("found"):
                etx, ety = self._capture.llm_to_screen(target_time_r["x"], target_time_r["y"])
                self._mouse.click_at(etx, ety)
                await self._wait(random.uniform(0.5, 0.8))
                log.info("send_interview_card_step8_end_time_selected", time=end_time)
                break
            else:
                if col_center_r:
                    ccx, ccy = self._capture.llm_to_screen(col_center_r["x"], col_center_r["y"])
                    pyautogui.moveTo(ccx, ccy)
                    await self._wait(0.3)
                    pyautogui.scroll(_picker_scroll, x=ccx, y=ccy)
                else:
                    self._capture.scroll_chat_dialog("down", amount=3)
                await self._wait(0.5)
                coord_path = self._capture.screenshot_for_coord("detect")
                picker_info_r = await self._analyzer.locate_time_picker(coord_path, "右", end_time)
                push_heartbeat()
        else:
            log.warning("send_interview_card_end_time_not_found", time=end_time)
            raise RuntimeError(
                f"面试卡片-结束时间定位失败：滚动 {max_scroll_attempts} 次仍未找到 {end_time}"
            )

        # Step 9: 点击发送按钮（复用 Step 2 缓存的坐标，无需重新 LLM 定位）
        if dry_run:
            log.info("send_interview_card_dry_run_stop_before_step9",
                     date=date, start_time=start_time, end_time=end_time)
            return
        await self._wait(0.3)
        sx, sy = self._capture.llm_to_screen(send_button["x"], send_button["y"])
        self._mouse.click_at(sx, sy)
        await self._wait(random.uniform(1.5, 2.0))

        # Step 10: 点击空白区域关闭"面试邀请已发出"确认弹窗
        blank_x, blank_y = self._capture.llm_to_screen(100, 600)
        self._mouse.click_at(blank_x, blank_y)
        await self._wait(random.uniform(0.5, 0.8))

        # Step 11: 验证发送是否成功
        verify_path = self._capture.screenshot("detect")
        messages = await self._analyzer.extract_chat_messages(verify_path)
        push_heartbeat()
        card_sent = any("发送了面试邀请" in m.get("content", "") for m in messages)
        if not card_sent:
            raise RuntimeError("面试卡片发送验证失败：对话中未检测到'发送了面试邀请'")

        log.info("send_interview_card_done", date=date, start=start_time, end=end_time)

    async def greet_recommended(self, target_position: str | None = None) -> dict:
        """
        进入推荐页，尝试打 5 次招呼。若当前视窗只剩"继续沟通"（已聊过的候选人）
        没有"打招呼"绿色实心按钮，就向下滚动一屏继续找，最多滚 MAX_SCROLLS 次。

        target_position: 目标岗位名（如 "AI布道师"）。
            若传入，会先检查推荐页岗位筛选是否匹配，不匹配则切换。
            若未传入或坐标未配置，跳过切换。

        返回 {"completed": int, "vip_exhausted": bool}
        """
        MAX_GREETS = 5           # 目标每轮打招呼次数
        MAX_SCROLLS = 6          # 找不到打招呼按钮时，最多下滚几次
        SCROLL_AMOUNT = 60       # 每次滚动的量（scroll_chat_list 单位）

        self._capture.activate_window()
        await self._wait(0.3)

        recommend_pos = self._config.screen.recommend_tab
        rx, ry = self._capture.img_to_screen(recommend_pos.img_x, recommend_pos.img_y)
        self._mouse.click_at(rx, ry)
        await self._wait(10)

        # 岗位筛选切换（若 target_position 指定且坐标已配置）
        if target_position:
            await self._ensure_recommend_position_filter(target_position)

        completed = 0
        vip_exhausted = False
        scrolls_since_last_hit = 0

        while completed < MAX_GREETS:
            coord_path = self._capture.screenshot_for_coord("detect")
            greet_info = await self._analyzer.locate_recommend_greet_button(coord_path)

            if not greet_info.get("found"):
                # 当前视窗没有"打招呼"绿实心按钮（可能全是"继续沟通"或已到底）
                # 向下滚动一屏再试；连续 MAX_SCROLLS 次都没找到才认为真没了
                if scrolls_since_last_hit >= MAX_SCROLLS:
                    log.info(
                        "greet_recommended_no_more_buttons_after_scroll",
                        completed=completed,
                        scrolls=scrolls_since_last_hit,
                    )
                    break
                log.info(
                    "greet_recommended_scroll_for_more",
                    completed=completed,
                    scroll_round=scrolls_since_last_hit + 1,
                )
                self._capture.scroll_chat_list("down", amount=SCROLL_AMOUNT)
                await self._wait(random.uniform(1.0, 1.5))
                scrolls_since_last_hit += 1
                continue

            # 命中：点按钮
            gx, gy = self._capture.llm_to_screen(greet_info["x"], greet_info["y"])
            self._mouse.click_at(gx, gy)
            await self._wait(random.uniform(1.5, 2.5))

            check_path = self._capture.screenshot_for_coord("detect")
            popup_info = await self._analyzer.check_payment_popup(check_path)

            if popup_info.get("found"):
                close_pos = self._config.screen.close_popup
                cx, cy = self._capture.img_to_screen(close_pos.img_x, close_pos.img_y)
                self._mouse.click_at(cx, cy)
                await self._wait(0.5)
                vip_exhausted = True
                log.info("greet_recommended_vip_exhausted", completed=completed)
                break

            completed += 1
            scrolls_since_last_hit = 0  # 打成功一次就重置滚动计数
            log.info("greet_recommended_success", completed=completed)

        messages_pos = self._config.screen.messages_tab
        mx, my = self._capture.img_to_screen(messages_pos.img_x, messages_pos.img_y)
        self._mouse.click_at(mx, my)
        await self._wait(0.5)

        log.info("greet_recommended_done", completed=completed, vip_exhausted=vip_exhausted)
        return {"completed": completed, "vip_exhausted": vip_exhausted}

    async def _ensure_recommend_position_filter(self, target: str):
        """
        检查推荐页岗位筛选是否是 target，不是则切换。
        任何步骤失败只 warn、不阻断打招呼流程。
        """
        filter_pos = getattr(self._config.screen, "recommend_position_filter", None)
        if filter_pos is None or (filter_pos.img_x == 0 and filter_pos.img_y == 0):
            log.warning("recommend_position_filter_coord_missing", target=target)
            return

        try:
            coord_path = self._capture.screenshot_for_coord("detect")
            result = await self._analyzer.check_recommend_position_filter(coord_path, target)
            log.info("recommend_position_filter_check", current=result.get("current_position"), target=target, matches=result.get("matches"))

            if result.get("matches"):
                return

            fx, fy = self._capture.img_to_screen(filter_pos.img_x, filter_pos.img_y)
            self._mouse.click_at(fx, fy)
            await self._wait(0.8)

            coord_path2 = self._capture.screenshot_for_coord("detect")
            item_info = await self._analyzer.locate_recommend_position_item(coord_path2, target)

            if not item_info.get("found"):
                log.warning("recommend_position_filter_target_not_found", target=target)
                return

            ix, iy = self._capture.llm_to_screen(item_info["x"], item_info["y"])
            self._mouse.click_at(ix, iy)
            await self._wait(2.0)
            log.info("recommend_position_filter_switched", target=target)
        except Exception as e:
            log.warning("recommend_position_filter_failed", error=str(e), target=target)
