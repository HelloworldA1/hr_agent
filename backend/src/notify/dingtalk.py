"""
钉钉自定义机器人客户端（加签模式）。

职责：
- 加签（HMAC-SHA256 + base64 + urlencode）
- HTTP 发送（httpx.AsyncClient）
- 非 2xx / errcode != 0 的指数退避重试（最多 2 次）
- 内存令牌桶限流（19 条 / 分钟，钉钉硬性上限 20 条 / 分钟）
- 通用去重（按 (dedup_key, ttl_seconds) 抑制，key 由 dispatcher 传入）

Fire-and-forget：所有异常都被吞在 send() 内部，返回 True/False 表示是否成功，
不向上抛出，绝不影响 Agent 主流程。
"""

import asyncio
import base64
import hashlib
import hmac
import time
import urllib.parse
from collections import deque
from typing import Any

import httpx

from src.utils.logger import get_logger

log = get_logger("notify.dingtalk")


class DingTalkClient:
    HTTP_TIMEOUT = 10.0  # 单次 HTTP 请求超时
    RATE_LIMIT_PER_MIN = 19  # 留 1 条余量给钉钉突发
    RATE_LIMIT_WINDOW = 60

    def __init__(self, webhook_url: str, secret: str):
        self._webhook = webhook_url
        self._secret = secret
        self._send_history: deque[float] = deque()  # 已发送时间戳（单调时间）
        self._dedup: dict[tuple, float] = {}  # dedup_key -> 过期时间戳
        self._lock = asyncio.Lock()

    def _sign(self, timestamp_ms: str) -> str:
        """严格按钉钉文档：HMAC-SHA256(secret, timestamp\\nsecret) → base64 → urlencode"""
        string_to_sign = f"{timestamp_ms}\n{self._secret}"
        hmac_code = hmac.new(
            self._secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        return urllib.parse.quote_plus(base64.b64encode(hmac_code))

    def _build_url(self) -> str:
        ts = str(round(time.time() * 1000))
        sign = self._sign(ts)
        sep = "&" if "?" in self._webhook else "?"
        return f"{self._webhook}{sep}timestamp={ts}&sign={sign}"

    def _rate_limit_check(self) -> bool:
        """令牌桶：60 秒滑窗内已发条数 >= 19 则拒绝。"""
        now = time.monotonic()
        while self._send_history and now - self._send_history[0] > self.RATE_LIMIT_WINDOW:
            self._send_history.popleft()
        if len(self._send_history) >= self.RATE_LIMIT_PER_MIN:
            log.warning("dingtalk_rate_limit_hit", pending=len(self._send_history))
            return False
        return True

    def _dedup_check(self, dedup_key: tuple | None, ttl_seconds: int) -> bool:
        """去重：命中且未过期返回 False（应跳过），否则记录并返回 True。"""
        if dedup_key is None or ttl_seconds <= 0:
            return True
        now = time.monotonic()
        # 顺便清一次过期条目，避免内存无限增长
        expired = [k for k, exp in self._dedup.items() if exp < now]
        for k in expired:
            del self._dedup[k]
        if dedup_key in self._dedup:
            log.info("dingtalk_dedup_suppress", key=str(dedup_key))
            return False
        self._dedup[dedup_key] = now + ttl_seconds
        return True

    async def send(
        self,
        payload: dict[str, Any],
        *,
        dedup_key: tuple | None = None,
        ttl_seconds: int = 0,
    ) -> bool:
        """
        发送消息。
        - payload: 钉钉标准消息体（含 msgtype/text/markdown/at 等）
        - dedup_key/ttl_seconds: 去重键与 TTL（秒）
        返回 True/False 表示是否成功；异常在内部吞掉，绝不抛出。
        """
        try:
            async with self._lock:
                if not self._dedup_check(dedup_key, ttl_seconds):
                    return False
                if not self._rate_limit_check():
                    return False
                self._send_history.append(time.monotonic())

            url = self._build_url()
            return await self._send_with_retry(url, payload)
        except Exception as e:
            log.error("dingtalk_send_unexpected_error", error=str(e))
            return False

    async def _send_with_retry(self, url: str, payload: dict) -> bool:
        backoff = [0, 1.0, 2.0]  # 首次立即，后续退避
        last_error = None
        async with httpx.AsyncClient(timeout=self.HTTP_TIMEOUT) as client:
            for attempt, delay in enumerate(backoff):
                if delay > 0:
                    await asyncio.sleep(delay)
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code // 100 != 2:
                        last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                        log.warning("dingtalk_http_error", attempt=attempt, error=last_error)
                        continue
                    data = resp.json()
                    errcode = data.get("errcode", 0)
                    if errcode != 0:
                        last_error = f"errcode={errcode}, errmsg={data.get('errmsg', '')}"
                        log.warning("dingtalk_api_error", attempt=attempt, error=last_error)
                        # 钉钉 errcode != 0 通常是配置/内容问题，重试也无用；但保留一次机会
                        if errcode in (130101,):  # 频率限制
                            continue
                        return False
                    log.info("dingtalk_send_success", msgtype=payload.get("msgtype"))
                    return True
                except (httpx.TimeoutException, httpx.HTTPError) as e:
                    last_error = f"{type(e).__name__}: {e}"
                    log.warning("dingtalk_network_error", attempt=attempt, error=last_error)
                    continue
        log.error("dingtalk_send_failed_all_retries", error=last_error)
        return False
