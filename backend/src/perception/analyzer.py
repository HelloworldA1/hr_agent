import asyncio
import json
import re

from json_repair import repair_json
from pydantic import BaseModel

from src.llm.client import LLMClient
from src.llm.prompts import (
    CHECK_PAYMENT_POPUP_PROMPT,
    CHECK_RECOMMEND_POSITION_FILTER_PROMPT,
    CHECK_REINVITE_PROMPT,
    CHECK_RESUME_CONSENT_PROMPT,
    CHECK_RESUME_PROMPT,
    EXTRACT_CHAT_MESSAGES_PROMPT,
    LOCATE_BUTTON_PROMPT,
    LOCATE_CALENDAR_DATE_PROMPT,
    LOCATE_CANDIDATE_PROMPT,
    LOCATE_CONSENT_BUTTON_PROMPT,
    LOCATE_INPUT_BOX_PROMPT,
    LOCATE_INTERVIEW_DIALOG_PROMPT,
    LOCATE_NOT_SUITABLE_BUTTON_PROMPT,
    LOCATE_PDF_DOWNLOAD_ICON_PROMPT,
    LOCATE_RECOMMEND_GREET_BUTTON_PROMPT,
    LOCATE_RECOMMEND_POSITION_ITEM_PROMPT,
    LOCATE_TIME_PICKER_PROMPT,
    SCAN_ALL_LIST_PROMPT,
    SCROLL_PAGE_PROMPT,
    VERIFY_CHAT_TARGET_PROMPT,
    VERIFY_CHAT_TARGET_LENIENT_PROMPT,
)
from src.utils.logger import get_logger
from src.utils.config_loader import load_config

log = get_logger("perception.analyzer")

_RISK_KEYWORDS = ["安全验证", "异常访问", "完成验证", "验证组件"]

LLM_CALL_TIMEOUT = 150.0


class ScrollPageResult(BaseModel):
    unread_candidates: list[str]
    is_end: bool = False


class ScreenAnalyzer:
    """截图分析器 — 调用 LLM 分析 BOSS 界面"""

    def __init__(self, llm_client: LLMClient):
        self._llm = llm_client

    async def _call_llm(self, method, *args) -> str:
        """带超时保护 + 一次重试的 LLM 调用包装。

        LLM 服务偶发抖动很常见（网络波动、代理排队、限流）—— 每次调用给 LLM_CALL_TIMEOUT
        秒响应窗口，若首次超时则**自动重试一次**（再给一次同样长度的窗口）。仍失败才向
        上抛内置 `TimeoutError`（带明确 message，避免 asyncio.TimeoutError 的 str() 为空
        导致熔断通知里 "失败原因" 是空字符串）。

        - 单次成功 → 立即返回
        - 首次超时 + 重试成功 → 返回，log 里能看到 attempt=2
        - 两次都超时 → 抛 TimeoutError("LLM 调用超时（150s 无响应，重试 1 次后仍失败）")
        """
        loop = asyncio.get_event_loop()
        last_err = None
        for attempt in (1, 2):
            try:
                return await asyncio.wait_for(
                    loop.run_in_executor(None, method, *args),
                    timeout=LLM_CALL_TIMEOUT,
                )
            except asyncio.TimeoutError as e:
                last_err = e
                log.warning("llm_call_timeout", attempt=attempt, timeout_s=LLM_CALL_TIMEOUT)
                if attempt < 2:
                    log.info("llm_call_retrying_after_timeout")
                    continue
        # 两次都超时
        raise TimeoutError(
            f"LLM 调用超时（{int(LLM_CALL_TIMEOUT)}s 无响应，重试 1 次后仍失败）"
        ) from last_err

    async def scan_page(self, screenshot_path: str, active_positions: list[str] = None) -> ScrollPageResult:
        """
        扫描滚动后的页面，提取候选人列表 + 判断是否到底。
        使用 OCR 精确识别名字，替代 LLM 视觉识别。
        active_positions: 数据库中活跃岗位名列表，用于校验提取结果
        """
        from src.perception.ocr import ocr_screenshot_with_boxes

        loop = asyncio.get_event_loop()
        ocr_items = await asyncio.wait_for(
            loop.run_in_executor(None, ocr_screenshot_with_boxes, screenshot_path),
            timeout=LLM_CALL_TIMEOUT,
        )

        if not ocr_items:
            log.warning("scan_page_ocr_empty")
            return ScrollPageResult(unread_candidates=[], is_end=False)

        from PIL import Image
        img = Image.open(screenshot_path)
        img_width = img.width
        list_x_max = int(img_width * 0.35)

        # 过滤出左侧列表区域的文字块
        left_items = []
        is_end = False

        for item in ocr_items:
            text = item["text"].strip()
            cx = item["center_x"]

            if cx > list_x_max:
                continue

            if "没有更多" in text:
                is_end = True
                continue

            left_items.append(item)

        # 策略1：匹配"姓名 岗位"或"姓名岗位"（无空格）格式
        candidates = []
        matched_indices = set()

        # 预处理：按长度降序的活跃岗位列表（用于策略 0 锚点切分）
        # 降序避免 "数据" 先命中挤掉 "数据标注"
        sorted_positions = sorted(active_positions or [], key=lambda p: -len(p))

        for idx, item in enumerate(left_items):
            text = item["text"].strip()
            # 跳过明显的 UI 元素
            # 注意：以下关键词均为 BOSS 直聘客户端固定 UI 标签，请勿加入常见岗位名中会出现的通用词
            # （如"数据"/"面试"/"推荐"曾在此列表中，导致含这些词的岗位候选人被误过滤）
            if any(kw in text for kw in ["全部", "未读", "批量", "消息", "沟通", "搜索", "职位", "道具", "更多", "账号", "权益", "BOSS", "直聘", "新招呼", "已约面"]):
                continue

            # 策略0（优先）：用已知岗位名做后缀锚点切分
            # 无论 OCR 加了空格与否，"文本去空格 → 后缀是否命中某已知岗位" 是最可靠的切分依据。
            # 避免了 OCR 空格位置错误（"郑登硕数 据标注"）和贪婪正则误切（"郑登硕数_据标注"）两类 bug。
            if sorted_positions:
                compact = text.replace(" ", "").replace("\t", "")
                matched_by_position = False
                for pos in sorted_positions:
                    if compact.endswith(pos):
                        name = compact[: -len(pos)].strip()
                        # 姓名合理性：2-6 个字符且全部中文（BOSS 候选人显示名通常 2-4 字，
                        # 给"梁女士"/"张小姐"这类 3-4 字宽一些余量）
                        if 2 <= len(name) <= 6 and all('一' <= c <= '鿿' for c in name):
                            candidates.append(f"{name}_{pos}")
                            matched_indices.add(idx)
                            matched_by_position = True
                            break
                if matched_by_position:
                    continue

            parts = text.split()
            if len(parts) >= 2:
                name = parts[0]
                position = " ".join(parts[1:])
                if len(name) >= 2 and len(position) >= 2:
                    candidates.append(f"{name}_{position}")
                    matched_indices.add(idx)
                    continue

            # 无空格情况：尝试用已知岗位关键词拆分
            # 匹配模式：2-4个字的名字 + 岗位名（以"AI"或中文岗位词开头）
            import re as _re
            m = _re.match(r'^([一-鿿]{2,4})(AI.+|[一-鿿].{2,})$', text)
            if m:
                name = m.group(1)
                position = m.group(2)
                if len(position) >= 2:
                    candidates.append(f"{name}_{position}")
                    matched_indices.add(idx)
                    continue

        # 策略2（兜底）：相邻 box 拼接
        # OCR 有时把"姓名"和"岗位"拆成两个独立 box，按 y 坐标相近 + x 递增关系拼接
        for idx, item in enumerate(left_items):
            if idx in matched_indices:
                continue
            text = item["text"].strip()
            # 候选名字特征：2-4个中文字符，不含数字和常见 UI 文字
            if not (2 <= len(text) <= 4):
                continue
            if any(kw in text for kw in ["全部", "未读", "批量", "消息", "沟通", "搜索", "职位", "道具", "更多", "账号", "权益", "BOSS", "直聘", "新招呼", "已约面", "还招吗"]):
                continue
            # 检查是否全是中文
            if not all('一' <= c <= '鿿' for c in text):
                continue
            # 向后查找相邻的岗位 box（y 坐标差 < 20px，x 在名字右边）
            for idx2, item2 in enumerate(left_items):
                if idx2 == idx or idx2 in matched_indices:
                    continue
                text2 = item2["text"].strip()
                y_diff = abs(item["center_y"] - item2["center_y"])
                x_after = item2["center_x"] > item["center_x"]
                if y_diff < 20 and x_after and len(text2) >= 2:
                    # 检查是否像岗位名（包含中文或AI，长度合理）
                    if any('一' <= c <= '鿿' for c in text2) or "AI" in text2:
                        candidates.append(f"{text}_{text2}")
                        matched_indices.add(idx)
                        matched_indices.add(idx2)
                        break

        # 岗位校验：只保留岗位在数据库中的候选人
        # 使用 SequenceMatcher 做模糊匹配以容忍 PaddleOCR 常见的漏字/错字
        # （如把 "AI数字化咨询顾问" 识别为 "A数字化咨询顾问" —— "AI" 的 I 被漏检）
        if active_positions:
            from difflib import SequenceMatcher
            validated = []
            # 命中该阈值即视为匹配。0.85 经验值：容忍 1-2 字符差异，避免不同岗位误匹配
            SIMILARITY_THRESHOLD = 0.85
            for c in candidates:
                parts = c.split("_", 1)
                if len(parts) != 2:
                    continue
                position = parts[1]
                matched_position = None
                for ap in active_positions:
                    # 精确子串命中（保留原有快速路径）
                    if position in ap or ap in position:
                        matched_position = ap
                        break
                    # 模糊匹配兜底
                    ratio = SequenceMatcher(None, position, ap).ratio()
                    if ratio >= SIMILARITY_THRESHOLD:
                        matched_position = ap
                        log.info(
                            "scan_page_fuzzy_position_match",
                            ocr_position=position,
                            db_position=ap,
                            ratio=round(ratio, 3),
                        )
                        break
                if matched_position:
                    # 用数据库里的规范岗位名替换 OCR 结果，避免后续下游用 "A数字化咨询顾问" 查库对不上
                    name = parts[0]
                    validated.append(f"{name}_{matched_position}")
            candidates = validated

        log.info("scan_page_ocr_done", candidates_count=len(candidates), is_end=is_end)
        return ScrollPageResult(unread_candidates=candidates, is_end=is_end)

    # async def scan_page_llm(self, screenshot_path: str) -> ScrollPageResult:
    #     """
    #     [原始 LLM 版本] 扫描滚动后的页面，提取候选人列表 + 判断是否到底
    #     """
    #     raw = await self._call_llm(self._llm.analyze_image, screenshot_path, SCROLL_PAGE_PROMPT)
    #     log.info("scan_page_response", response=raw[:200])
    #
    #     data = self._parse_json(raw)
    #     result = ScrollPageResult(**data)
    #
    #     log.info(
    #         "scan_page_done",
    #         candidates_count=len(result.unread_candidates),
    #         is_end=result.is_end,
    #     )
    #     return result

    async def scan_page_llm(
        self,
        screenshot_path: str,
        active_positions: list[str] | None = None,
    ) -> ScrollPageResult:
        """
        【新增 · 2026-07-20】用 MiniMax 多模态模型扫描未读列表页面。

        为什么要有这个：Paddle OCR 对含装饰性图标的姓名、以及 "AI" 这类短字符串识别率不稳
        （例：'AI布道师' 会被识别成 'A布道师'），需要 LLM 视觉作为更稳的替代方案。

        与老 scan_page（OCR）的对比：
        - 输入端：先 resize 到 1280×716（同 verify_chat_target_lenient 的 coord 截图逻辑）
        - 模型：走 self.config.scan_llm_model（默认 MiniMax-M2.5）
        - 白名单：把岗位白名单塞进 prompt，让 LLM 主动过滤，避免我方再拿正则去猜

        调用方需要保证 screenshot_path 已经是 1280×716 的 resized 图（scanner 侧负责）。
        active_positions 用于**后端侧**的岗位白名单过滤（LLM 不再感知白名单），
        避免 LLM 自作主张丢条目 / 或输出白名单外的岗位污染下游。
        """
        cfg = load_config().llm
        scan_model = cfg.scan_llm_model

        raw = await self._call_llm(
            self._llm.analyze_image,
            screenshot_path,
            SCROLL_PAGE_PROMPT,
            None,          # system
            scan_model,    # model override
        )
        log.info("scan_page_llm_response", model=scan_model, response=raw[:300])

        data = self._parse_json(raw)
        result = ScrollPageResult(**data)

        # 岗位白名单后端过滤（LLM 侧不知情） —— SequenceMatcher 阈值 0.85 与 OCR 版一致
        # 允许 LLM 抄字时 1-2 字符出入，也允许 DB 岗位是 "AI布道师" 而 LLM 抄成 "AI布道师 " 等
        if active_positions and result.unread_candidates:
            from difflib import SequenceMatcher
            SIMILARITY_THRESHOLD = 0.85
            filtered: list[str] = []
            for entry in result.unread_candidates:
                parts = entry.split("_", 1)
                if len(parts) != 2:
                    log.info("scan_page_llm_drop_no_underscore", entry=entry)
                    continue
                name, position = parts[0].strip(), parts[1].strip()
                if not name or not position:
                    continue
                matched: str | None = None
                for ap in active_positions:
                    if position == ap or position in ap or ap in position:
                        matched = ap
                        break
                    if SequenceMatcher(None, position, ap).ratio() >= SIMILARITY_THRESHOLD:
                        matched = ap
                        break
                if matched is None:
                    log.info("scan_page_llm_drop_position", entry=entry, position=position)
                    continue
                filtered.append(f"{name}_{matched}")
            result = ScrollPageResult(unread_candidates=filtered, is_end=result.is_end)

        log.info(
            "scan_page_llm_done",
            candidates_count=len(result.unread_candidates),
            is_end=result.is_end,
        )
        return result

    def _parse_json(self, text: str) -> dict:
        """从 LLM 输出中提取 JSON，处理可能的 markdown 包裹"""
        cleaned = text.strip()

        # 去掉 markdown 代码块
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if match:
            cleaned = match.group(1).strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass

        # fallback: json-repair 修复常见格式问题
        try:
            result = repair_json(cleaned, return_objects=True)
            if isinstance(result, (dict, list)):
                log.info("json_repaired", raw_preview=text[:100])
                return result
        except Exception:
            pass

        log.error("json_parse_failed", raw=text[:300])
        raise ValueError(f"LLM 返回的 JSON 格式异常，修复后仍无法解析")

    # ------------------------------------------------------------------
    # Step 2: 定位 / 检测方法
    # ------------------------------------------------------------------

    async def locate_buttons(self, screenshot_path: str) -> dict:
        """
        定位「全部」和「未读」按钮坐标
        返回: {"all_button": {"x": int, "y": int}, "unread_button": {"x": int, "y": int}}
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, LOCATE_BUTTON_PROMPT)
        log.info("locate_buttons_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_candidate(self, screenshot_path: str, name: str) -> dict:
        """
        定位候选人在列表中的坐标
        返回: {"found": bool, "x": int, "y": int} 或 {"found": false}
        """
        prompt = LOCATE_CANDIDATE_PROMPT.format(name=name)
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, prompt)
        log.info("locate_candidate_response", name=name, response=raw[:200])
        return self._parse_json(raw)

    async def check_resume(self, screenshot_path: str) -> dict:
        """
        检查对话中是否有 PDF 附件
        返回: {"has_resume": bool, "file_name": str|None}
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, CHECK_RESUME_PROMPT)
        log.info("check_resume_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_input_box(self, screenshot_path: str) -> dict:
        """
        定位消息输入框坐标
        返回: {"x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, LOCATE_INPUT_BOX_PROMPT)
        log.info("locate_input_box_response", response=raw[:200])
        return self._parse_json(raw)

    async def verify_chat_target(self, screenshot_path: str) -> str:
        """
        识别右侧对话窗口顶部显示的对话对象姓名
        返回: str — 纯姓名文字
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, VERIFY_CHAT_TARGET_PROMPT)
        name = raw.strip().strip('"').strip("'")
        log.info("verify_chat_target", name=name)
        return name

    async def verify_chat_target_lenient(self, screenshot_path: str, target: str) -> str:
        """LLM 视觉判断当前对话窗口是否是目标候选人（宽松匹配）。

        因 PaddleOCR 对含装饰性图标的姓名漏检率不可控（例：'梁女士' 后带小花图标会被
        PaddleOCR 完全漏检），改用 LLM 视觉判断作为 click_candidate 后的唯一 verify 方式。
        Prompt 已明确告知 LLM：允许字形轻微形变、忽略装饰图标、只看中文字符构成。

        Returns:
            "match" | "not_match" | "unsure"
            解析失败或 LLM 返回意外内容时，安全侧倾向于 "unsure"（放行）。
        """
        prompt = VERIFY_CHAT_TARGET_LENIENT_PROMPT.format(target=target)
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, prompt)
        result = raw.strip().strip('"').strip("'").strip("`").lower()
        # 抠出第一个词（防止 LLM 意外附加解释）
        first_token = result.split()[0] if result else ""
        if first_token in ("match", "not_match", "unsure"):
            log.info("verify_chat_target_lenient", target=target, result=first_token)
            return first_token
        log.warning("verify_chat_target_lenient_unexpected", target=target, raw=raw[:200])
        return "unsure"

    async def check_resume_consent(self, screenshot_path: str) -> dict:
        """
        检测对话中是否有同意按钮或已有 PDF 简历
        返回: {"consent_button": bool, "has_pdf": bool, "file_name": str|None}
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, CHECK_RESUME_CONSENT_PROMPT)
        log.info("check_resume_consent_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_consent_button(self, coord_screenshot_path: str) -> dict:
        """
        在 1280×716 缩略图中定位「同意」按钮坐标
        返回: {"x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, LOCATE_CONSENT_BUTTON_PROMPT)
        log.info("locate_consent_button_response", response=raw[:200])
        return self._parse_json(raw)

    async def scan_all_list(self, coord_screenshot_path: str) -> dict:
        """
        在 1280×716 缩略图中扫描「全部」列表，返回名字+坐标
        返回: {"candidates": [{"name": str, "x": int, "y": int}, ...], "is_end": bool}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, SCAN_ALL_LIST_PROMPT)
        log.info("scan_all_list_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_pdf_download_icon(self, coord_screenshot_path: str) -> dict:
        """
        在 1280×716 缩略图中定位 PDF 下载图标坐标
        返回: {"x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, LOCATE_PDF_DOWNLOAD_ICON_PROMPT)
        log.info("locate_pdf_download_icon_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_not_suitable_button(self, coord_screenshot_path: str) -> dict:
        """
        在 1280×716 缩略图中定位「不合适」按钮坐标
        返回: {"x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, LOCATE_NOT_SUITABLE_BUTTON_PROMPT)
        log.info("locate_not_suitable_button_response", response=raw[:200])
        return self._parse_json(raw)

    async def extract_chat_messages(self, screenshot_path: str) -> list[dict]:
        """
        从对话截图中提取所有可见消息
        返回: [{"role": "agent"|"candidate", "content": "..."}, ...]
        """
        raw = await self._call_llm(self._llm.analyze_image, screenshot_path, EXTRACT_CHAT_MESSAGES_PROMPT)
        log.info("extract_chat_messages_response", response=raw[:200])
        result = self._parse_json(raw)
        if isinstance(result, list):
            return result
        return []

    async def check_reinvite(self, coord_screenshot_path: str) -> dict:
        """
        检查是否弹出"面试已取消"卡片，定位"重新邀约"按钮
        返回: {"found": bool, "x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, CHECK_REINVITE_PROMPT)
        log.info("check_reinvite_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_interview_dialog(self, coord_screenshot_path: str) -> dict:
        """
        在 1280×716 缩略图中定位"线下面试邀请"弹窗内的元素
        返回: {"date_input": {"x", "y"}, "time_input": {"x", "y"}, "send_button": {"x", "y"}}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, LOCATE_INTERVIEW_DIALOG_PROMPT)
        log.info("locate_interview_dialog_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_calendar_date(self, coord_screenshot_path: str, target_day: str) -> dict:
        """
        在 1280×716 缩略图中定位日历中的目标日期
        返回: {"current_month": "YYYY-MM", "next_month_arrow": {"x", "y"}, "target_day": {"x", "y", "found": bool}}
        """
        prompt = LOCATE_CALENDAR_DATE_PROMPT.format(target_day=target_day)
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, prompt)
        log.info("locate_calendar_date_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_time_picker(self, coord_screenshot_path: str, column: str, target_hour: str) -> dict:
        """
        在 1280×716 缩略图中定位时间选择器中的目标时间
        column: "左" 或 "右"
        target_hour: 如 "14:00"
        返回: {"loose_time_tab": {"x", "y", "found": bool}, "target_time": {"x", "y", "found": bool}}
        """
        prompt = LOCATE_TIME_PICKER_PROMPT.format(column=column, target_hour=target_hour)
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, prompt)
        log.info("locate_time_picker_response", response=raw[:200])
        return self._parse_json(raw)

    # locate_save_button 已弃用：macOS 下载弹窗无法被 BOSS 窗口截图捕获，
    # 改用 AppleScript 直接点击（见 navigator.confirm_save_dialog）
    #
    # async def locate_save_button(self, coord_screenshot_path: str) -> dict:
    #     loop = asyncio.get_event_loop()
    #     raw = await loop.run_in_executor(
    #         None, self._llm.analyze_image, coord_screenshot_path, LOCATE_SAVE_BUTTON_PROMPT
    #     )
    #     log.info("locate_save_button_response", response=raw[:200])
    #     return self._parse_json(raw)

    async def locate_recommend_greet_button(self, coord_screenshot_path: str) -> dict:
        """
        在推荐页面定位第一个"打招呼"按钮
        返回: {"found": bool, "x": int, "y": int}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, LOCATE_RECOMMEND_GREET_BUTTON_PROMPT)
        log.info("locate_recommend_greet_button_response", response=raw[:200])
        return self._parse_json(raw)

    async def check_payment_popup(self, coord_screenshot_path: str) -> dict:
        """
        检查是否弹出 VIP 付费弹窗
        返回: {"found": bool}
        """
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, CHECK_PAYMENT_POPUP_PROMPT)
        log.info("check_payment_popup_response", response=raw[:200])
        return self._parse_json(raw)

    async def check_recommend_position_filter(self, coord_screenshot_path: str, target: str) -> dict:
        """
        检查推荐页岗位筛选当前显示的岗位是否与目标匹配。
        返回: {"current_position": str, "matches": bool}
        """
        prompt = CHECK_RECOMMEND_POSITION_FILTER_PROMPT.format(target=target)
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, prompt)
        log.info("check_recommend_position_filter_response", response=raw[:200])
        return self._parse_json(raw)

    async def locate_recommend_position_item(self, coord_screenshot_path: str, target: str) -> dict:
        """
        在推荐页岗位筛选下拉列表中定位目标岗位选项坐标。
        返回: {"found": bool, "x": int, "y": int}
        """
        prompt = LOCATE_RECOMMEND_POSITION_ITEM_PROMPT.format(target=target)
        raw = await self._call_llm(self._llm.analyze_image, coord_screenshot_path, prompt)
        log.info("locate_recommend_position_item_response", response=raw[:200])
        return self._parse_json(raw)

    async def detect_risk_control(self, screenshot_path: str) -> bool:
        """
        检测当前界面是否为风控验证页面。
        使用 OCR 提取文字，匹配关键词判定。
        """
        from src.perception.ocr import ocr_screenshot

        loop = asyncio.get_event_loop()
        text = await asyncio.wait_for(
            loop.run_in_executor(None, ocr_screenshot, screenshot_path),
            timeout=LLM_CALL_TIMEOUT,
        )
        for keyword in _RISK_KEYWORDS:
            if keyword in text:
                log.warning("risk_control_detected", keyword=keyword)
                return True
        return False

    @staticmethod
    def _ocr_screenshot(screenshot_path: str) -> str:
        """对截图执行 OCR，返回全部文本（兼容旧调用）"""
        from src.perception.ocr import ocr_screenshot
        return ocr_screenshot(screenshot_path)
