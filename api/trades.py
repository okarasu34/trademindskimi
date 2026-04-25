from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from typing import Optional
from datetime import datetime, timedelta

from db.database import get_db
from db.models import Trade, OrderStatus, User
from api.auth import get_current_user

router = APIRouter()

@router.get("")
async def get_trades(
    status: Optional[str] = None,
    symbol: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Trade).where(Trade.user_id == user.id)
    if status:
        query = query.where(Trade.status == status)
    if symbol:
        query = query.where(Trade.symbol == symbol)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar()

    query = query.order_by(desc(Trade.opened_at)).offset((page-1)*page_size).limit(page_size)
    result = await db.execute(query)
    trades = result.scalars().all()

    return {
        "total": total, "page": page, "page_size": page_size,
        "trades": [_serialize(t) for t in trades],
    }

@router.get("/open")
async def get_open_trades(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Trade).where(
            Trade.user_id == user.id,
            Trade.status == OrderStatus.OPEN,
        ).order_by(desc(Trade.opened_at))
    )
    return [_serialize(t) for t in result.scalars().all()]

@router.get("/stats")
async def get_stats(
    period: str = "all",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    base_q = select(Trade).where(Trade.user_id == user.id, Trade.status == OrderStatus.CLOSED)
    now = datetime.utcnow()
    if period == "today":
        base_q = base_q.where(Trade.closed_at >= now.replace(hour=0, minute=0, second=0))
    elif period == "week":
        base_q = base_q.where(Trade.closed_at >= now - timedelta(days=7))
    elif period == "month":
        base_q = base_q.where(Trade.closed_at >= now - timedelta(days=30))

    result = await db.execute(base_q)
    trades = result.scalars().all()

    if not trades:
        return _empty_stats()

    pnls = [t.pnl or 0 for t in trades]
    winning = [p for p in pnls if p > 0]
    losing = [p for p in pnls if p < 0]

    equity = 0
    peak = 0
    max_dd = 0
    for p in pnls:
        equity += p
        peak = max(peak, equity)
        dd = (peak - equity) / max(peak, 1) * 100
        max_dd = max(max_dd, dd)

    gross_profit = sum(winning)
    gross_loss = abs(sum(losing))

    return {
        "period": period,
        "total_trades": len(trades),
        "winning_trades": len(winning),
        "losing_trades": len(losing),
        "win_rate": round(len(winning)/len(trades)*100, 2),
        "total_pnl": round(sum(pnls), 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "profit_factor": round(gross_profit/gross_loss, 2) if gross_loss > 0 else 0,
        "max_drawdown_pct": round(max_dd, 2),
        "avg_pnl": round(sum(pnls)/len(trades), 2),
    }

def _serialize(t: Trade):
    return {
        "id": str(t.id), "symbol": t.symbol,
        "side": t.side.value if t.side else None,
        "status": t.status.value if t.status else None,
        "entry_price": t.entry_price, "exit_price": t.exit_price,
        "lot_size": t.lot_size, "pnl": t.pnl, "pnl_pct": t.pnl_pct,
        "stop_loss": t.stop_loss, "take_profit": t.take_profit,
        "ai_confidence": t.ai_confidence, "ai_reasoning": t.ai_reasoning,
        "opened_at": t.opened_at.isoformat() if t.opened_at else None,
        "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        "closed_by": t.closed_by,
    }

def _empty_stats():
    return {
        "total_trades": 0, "winning_trades": 0, "losing_trades": 0,
        "win_rate": 0, "total_pnl": 0, "profit_factor": 0,
        "max_drawdown_pct": 0, "avg_pnl": 0,
    }
