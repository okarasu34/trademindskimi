from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from loguru import logger
from datetime import datetime
from sqlalchemy import select

from db.database import AsyncSessionLocal
from db.models import BotConfig, BotStatus
from db.redis_client import publish
from bot.trading_bot import TradingBot
from core.config import settings

scheduler = AsyncIOScheduler(timezone="UTC")

async def run_all_bots():
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(BotConfig).where(BotConfig.status == BotStatus.RUNNING)
        )
        configs = result.scalars().all()

        for config in configs:
            try:
                bot = TradingBot(user_id=str(config.user_id))
                await bot._scan_and_execute()
                await bot._manage_positions(db)
            except Exception as e:
                logger.error(f"Bot execution failed for {config.user_id}: {e}")
                config.error_count = (config.error_count or 0) + 1
                if config.error_count >= config.max_errors:
                    config.status = BotStatus.ERROR
                    logger.critical(f"Bot {config.user_id} set to ERROR state")
                await db.commit()

async def health_check_all_bots():
    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                select(BotConfig).where(BotConfig.status == BotStatus.RUNNING)
            )
            configs = result.scalars().all()
            for config in configs:
                await publish(f"health:{config.user_id}", {
                    "status": "healthy",
                    "checked_at": datetime.utcnow().isoformat(),
                    "daily_pnl": config.daily_pnl,
                })
        except Exception as e:
            logger.error(f"Health check failed: {e}")

async def reset_daily_stats():
    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(select(BotConfig))
            configs = result.scalars().all()
            for config in configs:
                config.daily_pnl = 0.0
                config.daily_loss = 0.0
                config.error_count = 0
            await db.commit()
            logger.info("Daily stats reset")
        except Exception as e:
            logger.error(f"Daily reset failed: {e}")

def setup_scheduler():
    scheduler.add_job(
        run_all_bots,
        IntervalTrigger(seconds=settings.SCAN_INTERVAL_SECONDS),
        id="main_trading_engine",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        health_check_all_bots,
        IntervalTrigger(seconds=settings.HEALTH_CHECK_INTERVAL_SECONDS),
        id="health_check",
        replace_existing=True,
    )
    scheduler.add_job(
        reset_daily_stats,
        CronTrigger(hour=0, minute=0),
        id="daily_reset",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started")
