from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional

from db.database import get_db
from db.models import BotConfig, BotStatus, User
from api.auth import get_current_user

router = APIRouter()

class BotConfigUpdate(BaseModel):
    status: Optional[str] = None
    balance: Optional[float] = None
    risk_per_trade_pct: Optional[float] = None
    max_daily_loss_pct: Optional[float] = None
    max_positions: Optional[int] = None
    ai_enabled: Optional[bool] = None
    ai_min_confidence: Optional[float] = None
    allowed_symbols: Optional[list] = None

@router.get("/config")
async def get_config(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BotConfig).where(BotConfig.user_id == user.id)
    )
    config = result.scalar_one_or_none()
    if not config:
        config = BotConfig(user_id=user.id, is_demo=True)
        db.add(config)
        await db.commit()
        await db.refresh(config)
    return {
        "id": str(config.id), "status": config.status.value,
        "is_demo": config.is_demo, "balance": config.balance,
        "daily_pnl": config.daily_pnl, "total_pnl": config.total_pnl,
        "risk_per_trade_pct": config.risk_per_trade_pct,
        "max_positions": config.max_positions,
        "ai_enabled": config.ai_enabled,
        "ai_min_confidence": config.ai_min_confidence,
        "allowed_symbols": config.allowed_symbols,
        "last_scan_at": config.last_scan_at.isoformat() if config.last_scan_at else None,
    }

@router.put("/config")
async def update_config(
    body: BotConfigUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BotConfig).where(BotConfig.user_id == user.id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(404, "Config not found")

    if body.status:
        try:
            config.status = BotStatus(body.status)
        except ValueError:
            raise HTTPException(400, f"Invalid status: {body.status}")

    for field in ["balance", "risk_per_trade_pct", "max_daily_loss_pct", 
                  "max_positions", "ai_enabled", "ai_min_confidence", "allowed_symbols"]:
        value = getattr(body, field, None)
        if value is not None:
            setattr(config, field, value)

    await db.commit()
    return {"message": "Config updated", "status": config.status.value}

@router.post("/start")
async def start_bot(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BotConfig).where(BotConfig.user_id == user.id)
    )
    config = result.scalar_one_or_none()
    if not config:
        config = BotConfig(user_id=user.id, is_demo=True)
        db.add(config)
    config.status = BotStatus.RUNNING
    config.error_count = 0
    await db.commit()
    return {"message": "Bot started", "status": "running"}

@router.post("/stop")
async def stop_bot(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BotConfig).where(BotConfig.user_id == user.id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(404, "Config not found")
    config.status = BotStatus.STOPPED
    await db.commit()
    return {"message": "Bot stopped", "status": "stopped"}
