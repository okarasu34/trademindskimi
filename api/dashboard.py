from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timedelta

from db.database import get_db
from db.models import Trade, OrderStatus, BotConfig, User
from api.auth import get_current_user

router = APIRouter()

@router.get("/summary")
async def dashboard_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    config_result = await db.execute(
        select(BotConfig).where(BotConfig.user_id == user.id)
    )
    config = config_result.scalar_one_or_none()

    today = datetime.utcnow().replace(hour=0, minute=0, second=0)
    trades_result = await db.execute(
        select(Trade).where(
            Trade.user_id == user.id,
            Trade.opened_at >= today,
        )
    )
    today_trades = trades_result.scalars().all()

    open_result = await db.execute(
        select(Trade).where(
            Trade.user_id == user.id,
            Trade.status == OrderStatus.OPEN,
        )
    )
    open_trades = open_result.scalars().all()

    total_pnl = sum(t.pnl or 0 for t in today_trades)
    wins = sum(1 for t in today_trades if (t.pnl or 0) > 0)

    return {
        "bot_status": config.status.value if config else "stopped",
        "is_demo": config.is_demo if config else True,
        "balance": config.balance if config else 10000.0,
        "daily_pnl": config.daily_pnl if config else 0.0,
        "total_pnl": config.total_pnl if config else 0.0,
        "today_trades": len(today_trades),
        "today_wins": wins,
        "open_positions": len(open_trades),
        "max_positions": config.max_positions if config else 5,
    }

@router.get("/performance")
async def performance(
    days: int = 30,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from_date = datetime.utcnow() - timedelta(days=days)
    result = await db.execute(
        select(Trade).where(
            Trade.user_id == user.id,
            Trade.status == OrderStatus.CLOSED,
            Trade.closed_at >= from_date,
        ).order_by(Trade.closed_at)
    )
    trades = result.scalars().all()

    if not trades:
        return {"period_days": days, "equity_curve": [], "trades": []}

    equity = 10000.0
    curve = []
    for t in trades:
        equity += t.pnl or 0
        curve.append({
            "date": t.closed_at.isoformat(),
            "equity": round(equity, 2),
            "pnl": round(t.pnl or 0, 2),
        })

    return {
        "period_days": days,
        "total_trades": len(trades),
        "final_equity": round(equity, 2),
        "equity_curve": curve,
    }
