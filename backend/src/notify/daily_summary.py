"""每日汇总定时任务：每天到达 settings.yaml.dingtalk.daily_summary_time 时触发一次。"""

import asyncio
from datetime import datetime, timedelta

import aiomysql

from src.db.crud import get_dashboard_stats
from src.db.database import get_pool
from src.utils.config_loader import load_config
from src.utils.logger import get_logger

log = get_logger("notify.daily_summary")


def _parse_hhmm(hhmm: str) -> tuple[int, int]:
    parts = hhmm.strip().split(":")
    return int(parts[0]), int(parts[1])


def _seconds_until(target_hour: int, target_minute: int) -> float:
    now = datetime.now()
    target = now.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def daily_summary_loop():
    """
    后台任务：轮询等到目标时刻，查数据库汇总并推送。
    去重由 dispatcher 保证（date 作为 dedup_key，24 小时窗口）。
    """
    from src.notify import notify_event

    while True:
        try:
            cfg = load_config()
            if not cfg.dingtalk.enabled or not cfg.dingtalk.events.daily_summary:
                # 未启用，睡 1 小时再检查（允许运行时改配置）
                await asyncio.sleep(3600)
                continue

            try:
                hh, mm = _parse_hhmm(cfg.dingtalk.daily_summary_time)
            except Exception as e:
                log.warning("daily_summary_time_parse_failed", raw=cfg.dingtalk.daily_summary_time, error=str(e))
                await asyncio.sleep(3600)
                continue

            wait_s = _seconds_until(hh, mm)
            log.info("daily_summary_wait", seconds=int(wait_s), target=f"{hh:02d}:{mm:02d}")
            await asyncio.sleep(wait_s)

            # 到点了，查数据库
            pool = await get_pool()
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    stats = await get_dashboard_stats(cur)

            today_str = datetime.now().strftime("%Y-%m-%d")
            await notify_event("daily_summary", {
                "date": today_str,
                "stats": stats,
            })
            log.info("daily_summary_sent", date=today_str, stats=stats)

            # 睡到明天再计算下一次；简单粗暴睡 61 秒避免同一分钟内重复触发
            await asyncio.sleep(61)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.error("daily_summary_loop_error", error=str(e))
            # 出错睡 5 分钟后再试，避免死循环
            await asyncio.sleep(300)
