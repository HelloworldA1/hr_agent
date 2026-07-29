import asyncio
import json
import shutil
from datetime import datetime
from pathlib import Path

from src.interaction.navigator import BossNavigator
from src.perception.analyzer import ScreenAnalyzer
from src.perception.capture import DesktopCapture
from src.utils.logger import get_logger

log = get_logger("perception.scanner")

MAX_PAGES = 10


class ScanRound:
    """一轮扫描的结果"""

    def __init__(self, round_id: str, round_dir: Path):
        self.round_id = round_id
        self.round_dir = round_dir
        self.status = "in_progress"
        self.started_at = datetime.now().isoformat()
        self.completed_at: str | None = None
        self.pages: list[dict] = []
        self.merged_candidates: list[str] = []
        self._seen: set[str] = set()

    @property
    def total_pages(self) -> int:
        return len(self.pages)

    @property
    def total_candidates(self) -> int:
        return len(self.merged_candidates)

    def add_page(self, page_num: int, screenshot: str, llm_response: dict, candidates: list[str]):
        new = [c for c in candidates if c not in self._seen]
        self._seen.update(new)
        self.merged_candidates.extend(new)

        self.pages.append({
            "page": page_num,
            "screenshot": Path(screenshot).name,
            "timestamp": datetime.now().isoformat(),
            "llm_response": llm_response,
            "new_candidates": new,
        })

    def complete(self):
        self.status = "completed"
        self.completed_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "round_id": self.round_id,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "pages": self.pages,
            "merged_candidates": self.merged_candidates,
            "total_pages": self.total_pages,
            "total_candidates": self.total_candidates,
        }


class UnreadScanner:
    """编排完整的滚动扫描流程"""

    def __init__(self, capture: DesktopCapture, analyzer: ScreenAnalyzer, navigator: BossNavigator):
        self._capture = capture
        self._analyzer = analyzer
        self._navigator = navigator
        self._detect_dir = Path(capture._screenshots_dir) / "detect"
        # Windows 操作较慢，额外延时
        from src.utils.config_loader import load_config
        config = load_config()
        self._extra_delay = 3.0 if config.platform == "windows" else 0.0
        # 【新增 · 2026-07-20】未读列表提取是否走 MiniMax 多模态（默认关，走 OCR）
        self._scan_llm_enabled = getattr(config.llm, "scan_llm_enabled", False)

    def _prepare_llm_screenshot(self, screenshot_path: str) -> str:
        """
        【新增 · 2026-07-20】把原始截图 resize 到 1280×716（MiniMax/Claude 视觉最佳档位），
        返回同目录下 _coord.png 后缀的新路径。已存在则复用。
        """
        from PIL import Image
        p = Path(screenshot_path)
        coord_path = p.with_name(p.stem + "_coord.png")
        if coord_path.exists():
            return str(coord_path)
        img = Image.open(screenshot_path)
        img.resize((1280, 716), Image.LANCZOS).save(coord_path)
        return str(coord_path)

    async def _scan_page(self, screenshot_path: str, active_positions: list[str]):
        """
        按配置分派：开关开走 Kimi；关或调用失败落回 OCR。
        白名单过滤在此处完成（过滤后为空 = 当前页没有需要处理的人 → 停止翻页）。
        """
        if not self._scan_llm_enabled:
            return await self._analyzer.scan_page(screenshot_path, active_positions)

        try:
            coord_path = self._prepare_llm_screenshot(screenshot_path)
            result = await self._analyzer.scan_page_llm(coord_path, active_positions)
            if not result.unread_candidates:
                log.warning("scan_page_llm_returned_empty_fallback_ocr")
                return await self._analyzer.scan_page(screenshot_path, active_positions)
            return result
        except Exception as e:
            log.warning("scan_page_llm_failed_fallback_ocr", error=str(e))
            return await self._analyzer.scan_page(screenshot_path, active_positions)

    async def scan_all(self) -> ScanRound:
        """
        完整扫描流程：
        1. reset_to_unread()（强制刷新，不依赖 LLM 判断按钮状态）
        2. 截图 + scan_page 获取第一页候选人
        3. 列表为空 → 无未读，结束
        4. 列表非空 → 滚动扫描后续页面
        """
        # 预加载活跃岗位列表，用于 OCR 提取时校验
        from src.db.database import get_pool
        import aiomysql
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute("SELECT title FROM jd_positions WHERE is_active = 1")
                rows = await cur.fetchall()
        active_positions = [r["title"] for r in rows] if rows else []

        round_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        round_dir = self._detect_dir / f"round_{round_id}"
        scan = ScanRound(round_id, round_dir)

        # 强制刷新：点「全部」→ 点「未读」，确保列表只显示未读对话
        await self._navigator.reset_to_unread()
        await asyncio.sleep(0.5 + self._extra_delay)

        # 第一页截图 + scan_page（含白名单过滤）
        page1_path = self._capture.screenshot_to_round(round_dir, 1)
        result = await self._scan_page(page1_path, active_positions)

        first_candidates = result.unread_candidates or []
        scan.add_page(1, page1_path, result.model_dump(), first_candidates)
        self._save(scan)

        if not first_candidates:
            log.info("no_unread_messages")
            scan.complete()
            self._save(scan)
            self._capture.switch_back()
            return scan

        log.info("page_scanned", page=1, new=len(first_candidates), total=scan.total_candidates)

        # 滚动扫描后续页面
        for page_num in range(2, MAX_PAGES + 1):
            self._capture.scroll_chat_list("down", amount=13)
            await asyncio.sleep(0.6 + self._extra_delay)
            page_path = self._capture.screenshot_to_round(round_dir, page_num)
            result = await self._scan_page(page_path, active_positions)

            scan.add_page(page_num, page_path, result.model_dump(), result.unread_candidates)
            self._save(scan)

            new_count = len(scan.pages[-1]["new_candidates"])
            log.info("page_scanned", page=page_num, new=new_count, total=scan.total_candidates, is_end=result.is_end)

            if result.is_end:
                log.info("scan_end_marker_found", page=page_num)
                break
            if new_count == 0:
                log.info("scan_no_new_candidates", page=page_num)
                break

        scan.complete()
        self._save(scan)
        self._cleanup_old_rounds(keep=3)

        self._capture.switch_back()

        log.info(
            "scan_complete",
            total_pages=scan.total_pages,
            total_candidates=scan.total_candidates,
        )
        return scan

    def _save(self, scan: ScanRound):
        """实时保存 scan_result.json"""
        result_path = scan.round_dir / "scan_result.json"
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(scan.to_dict(), f, ensure_ascii=False, indent=2)

    def _cleanup_old_rounds(self, keep: int = 3):
        """只保留最近 N 个 round 文件夹"""
        if not self._detect_dir.exists():
            return

        rounds = sorted(
            [d for d in self._detect_dir.iterdir() if d.is_dir() and d.name.startswith("round_")],
            key=lambda d: d.name,
        )

        if len(rounds) <= keep:
            return

        for old_round in rounds[:-keep]:
            shutil.rmtree(old_round)
            log.info("old_round_deleted", path=str(old_round))
