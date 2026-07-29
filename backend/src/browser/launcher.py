import asyncio
import subprocess
import os
from pathlib import Path

from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("browser.launcher")


class BrowserLauncher:
    """管理 Playwright CDP 连接（Chrome 由用户手动启动）"""

    def __init__(self):
        self._config = load_config().browser
        self._playwright = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    @property
    def page(self) -> Page | None:
        return self._page

    @property
    def is_connected(self) -> bool:
        if self._browser is None:
            return False
        try:
            return self._browser.is_connected
        except Exception:
            return False

    async def connect(self) -> Page:
        """连接到已启动的 Chrome CDP 端口"""
        await self._wait_for_cdp_ready(timeout=5.0)

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.connect_over_cdp(
            f"http://127.0.0.1:{self._config.cdp_port}"
        )
        log.info("cdp_connected")

        self._context = self._browser.contexts[0]
        self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()

        log.info("page_ready", url=self._page.url)
        return self._page

    async def disconnect(self):
        """断开 CDP 连接（不关闭 Chrome）"""
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
            self._context = None
            self._page = None

        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
            log.info("cdp_disconnected")

    async def _wait_for_cdp_ready(self, timeout: float = 5.0):
        """检测 CDP 端口是否可连接"""
        import aiohttp

        url = f"http://127.0.0.1:{self._config.cdp_port}/json/version"
        deadline = asyncio.get_event_loop().time() + timeout

        while asyncio.get_event_loop().time() < deadline:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=2)) as resp:
                        if resp.status == 200:
                            log.info("cdp_port_ready")
                            return
            except Exception:
                pass
            await asyncio.sleep(0.5)

        raise TimeoutError(
            f"无法连接到 Chrome 调试端口 {self._config.cdp_port}，请确认 Chrome 已使用调试模式启动"
        )

    async def _find_boss_page(self) -> Page:
        """在已打开的 tabs 中找到 BOSS 聊天页"""
        for page in self._context.pages:
            if "zhipin.com" in page.url:
                return page
        return None


# 全局单例
_launcher: BrowserLauncher | None = None


def get_launcher() -> BrowserLauncher:
    global _launcher
    if _launcher is None:
        _launcher = BrowserLauncher()
    return _launcher
