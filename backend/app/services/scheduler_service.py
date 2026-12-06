import asyncio
from typing import Optional
from app.core.config import settings
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.services.news_service import refresh_live_news

logger = get_logger("truthlens.scheduler")

_scheduler_task: Optional[asyncio.Task] = None


async def _periodic_news_loop():
    interval_seconds = max(5, settings.NEWS_REFRESH_INTERVAL_MINUTES) * 60
    # Wait briefly after startup before first background refresh
    await asyncio.sleep(10)
    while True:
        db = None
        try:
            db = SessionLocal()
            result = await refresh_live_news(db)
            logger.info(
                f"Scheduled news refresh completed: status={result['status']}, "
                f"fetched={result['fetched']}, inserted={result['inserted']}"
            )
        except asyncio.CancelledError:
            logger.info("Scheduled news refresh loop cancelled.")
            break
        except Exception as e:
            logger.warning(f"Scheduled news refresh failed (will retry next cycle): {e}")
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    pass
        await asyncio.sleep(interval_seconds)


def start_scheduler():
    global _scheduler_task
    if not settings.ENABLE_BACKGROUND_SCHEDULER:
        logger.info("Background news scheduler disabled by configuration.")
        return
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_periodic_news_loop())
        logger.info(
            f"Background news scheduler started (interval: {settings.NEWS_REFRESH_INTERVAL_MINUTES} min)."
        )


async def stop_scheduler():
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
    _scheduler_task = None
