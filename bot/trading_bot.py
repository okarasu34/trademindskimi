import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger
import pandas as pd

from db.database import AsyncSessionLocal
from db.models import (
    BotConfig, BotStatus, Strategy, Symbol, Trade, OrderStatus,
    TradeSide, SignalLog, BotHealthLog
)
from db.redis_client import publish
from strategies import create_strategy, SignalType
from services.ai_engine import analyze_market
from risk.manager import RiskManager
from data.provider import DataProvider
from notifications.notifier import Notifier
from core.config import settings

class TradingBot:
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.data_provider = DataProvider(demo_mode=settings.DEMO_MODE)
        self.running = False
        self.error_count = 0
        self.max_errors = 10
        self.semaphore = asyncio.Semaphore(3)
        logger.info(f"Bot initialized for user {user_id}")

    async def _scan_and_execute(self):
        async with AsyncSessionLocal() as db:
            try:
                config = await self._get_config(db)
                if not config or config.status != BotStatus.RUNNING:
                    return

                strategies = await self._get_active_strategies(db)
                if not strategies:
                    logger.info(f"[{self.user_id}] No active strategies")
                    return

                symbols = await self._get_symbols(db, config)
                if not symbols:
                    logger.warning(f"[{self.user_id}] No symbols configured")
                    return

                account_info = await self._get_account_state(db, config)

                logger.info(f"[{self.user_id}] Scanning: {len(strategies)} strategies x {len(symbols)} symbols")

                tasks = []
                for strategy in strategies:
                    for symbol in symbols:
                        task = self._analyze_symbol(db, symbol, strategy, config, account_info)
                        tasks.append(task)

                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, Exception):
                        logger.error(f"[{self.user_id}] Analysis error: {result}")

                config.last_scan_at = datetime.utcnow()
                await db.commit()

            except Exception as e:
                self.error_count += 1
                logger.error(f"[{self.user_id}] Scan error ({self.error_count}/{self.max_errors}): {e}")
                await self._log_health(db, "error", str(e))
                if self.error_count >= self.max_errors:
                    logger.critical(f"[{self.user_id}] Max errors reached, stopping bot")
                    config.status = BotStatus.ERROR
                    await db.commit()

    async def _analyze_symbol(self, db: AsyncSession, symbol: Symbol, 
                              strategy: Strategy, config: BotConfig, 
                              account_info: Dict[str, Any]):
        async with self.semaphore:
            try:
                price_data = await self.data_provider.get_current_price(symbol.name)
                ohlcv = await self.data_provider.get_ohlcv(symbol.name, limit=200)

                if ohlcv is None or len(ohlcv) < 50:
                    return

                current_price = price_data["price"]

                # Technical Strategy Signal
                strat_engine = create_strategy(
                    strategy.strategy_type.value,
                    strategy.name,
                    strategy.parameters
                )
                signal = await strat_engine.analyze(ohlcv, current_price, account_info)

                # AI Overlay
                if config.ai_enabled and strategy.use_ai_overlay and settings.AI_ENABLED:
                    ai_signal = await self._get_ai_signal(
                        symbol, strategy, ohlcv, current_price, 
                        price_data, account_info, config
                    )
                    if signal.type != SignalType.HOLD and ai_signal.get("signal") == signal.type.value:
                        signal.confidence = min(0.95, (signal.confidence + ai_signal.get("confidence", 0)) / 2 + 0.1)
                        signal.reasoning += f" | AI: {ai_signal.get('reasoning', '')}"
                    elif signal.type != SignalType.HOLD and ai_signal.get("signal") == "hold":
                        signal.type = SignalType.HOLD
                        signal.reasoning += " | AI vetoed"

                await self._log_signal(db, symbol, strategy, signal, current_price)

                if signal.type in (SignalType.BUY, SignalType.SELL):
                    await self._execute_trade(db, symbol, strategy, signal, 
                                             config, account_info, current_price)

            except Exception as e:
                logger.error(f"[{self.user_id}] {symbol.name} analysis error: {e}")

    async def _get_ai_signal(self, symbol: Symbol, strategy: Strategy,
                             ohlcv: pd.DataFrame, current_price: float,
                             price_data: Dict[str, Any],
                             account_info: Dict[str, Any],
                             config: BotConfig) -> Dict[str, Any]:
        indicators = {
            "rsi": self._quick_rsi(ohlcv),
            "ema_20": ohlcv["close"].ewm(span=20).mean().iloc[-1],
            "ema_50": ohlcv["close"].ewm(span=50).mean().iloc[-1],
            "atr": (ohlcv["high"] - ohlcv["low"]).rolling(14).mean().iloc[-1],
            "volume_sma": ohlcv.get("volume", pd.Series([1]*len(ohlcv))).rolling(20).mean().iloc[-1],
        }

        news = await self.data_provider.get_news(symbol.name, 3)
        events = await self.data_provider.get_economic_events(symbol.name[:3], 4)

        return await analyze_market(
            symbol=symbol.name,
            market_type=symbol.market_type.value,
            strategy_name=strategy.name,
            strategy_params=strategy.parameters,
            indicators=indicators,
            recent_news=news,
            economic_events=events,
            current_price=current_price,
            bid=price_data.get("bid", current_price),
            ask=price_data.get("ask", current_price),
            spread=price_data.get("spread", 0),
            open_positions=account_info.get("open_positions_count", 0),
            max_positions=config.max_positions,
            account_balance=config.balance,
            daily_pnl=config.daily_pnl,
            max_daily_loss_pct=config.max_daily_loss_pct * 100,
            max_risk_pct=config.risk_per_trade_pct * 100,
            ai_system_prompt_override=strategy.ai_system_prompt,
        )

    async def _execute_trade(self, db: AsyncSession, symbol: Symbol,
                             strategy: Strategy, signal,
                             config: BotConfig, account_info: Dict[str, Any],
                             current_price: float):

        risk_mgr = RiskManager({
            "balance": config.balance,
            "daily_pnl": config.daily_pnl,
            "max_daily_loss_pct": config.max_daily_loss_pct,
            "risk_per_trade_pct": config.risk_per_trade_pct,
            "max_positions": config.max_positions,
            "max_positions_per_symbol": config.max_positions_per_symbol,
            "ai_min_confidence": config.ai_min_confidence,
        })

        open_positions = await self._get_open_positions(db)
        symbol_positions = await self._get_symbol_positions(db, symbol.id)

        risk_check = await risk_mgr.validate_trade(
            {"confidence": signal.confidence, "entry_price": signal.entry_price,
             "stop_loss": signal.stop_loss, "take_profit": signal.take_profit},
            symbol.name, current_price, open_positions,
            len(open_positions), symbol_positions
        )

        if not risk_check.passed:
            logger.info(f"[{self.user_id}] Risk blocked {symbol.name}: {risk_check.reason}")
            return

        side = TradeSide.BUY if signal.type == SignalType.BUY else TradeSide.SELL
        entry_price = signal.entry_price or current_price
        lot_size = risk_check.adjusted_size or 0.01
        commission = entry_price * lot_size * 0.001

        trade = Trade(
            user_id=self.user_id,
            strategy_id=strategy.id,
            symbol_id=symbol.id,
            side=side,
            status=OrderStatus.OPEN,
            trade_mode=symbol.market_type,
            entry_price=entry_price,
            current_price=entry_price,
            lot_size=lot_size,
            volume=lot_size * 100000,
            stop_loss=signal.stop_loss,
            take_profit=signal.take_profit,
            commission=commission,
            currency="USD",
            ai_reasoning=signal.reasoning,
            ai_confidence=signal.confidence,
            ai_model=settings.ANTHROPIC_MODEL if config.ai_enabled else None,
            signals_used=[strategy.strategy_type.value],
            strategy_params=strategy.parameters,
            opened_at=datetime.utcnow(),
            broker="demo",
        )

        db.add(trade)
        config.last_trade_at = datetime.utcnow()
        await db.commit()

        notifier = Notifier(self.user_id)
        await notifier.send_trade_opened({
            "symbol": symbol.name, "side": side.value,
            "entry_price": entry_price, "stop_loss": signal.stop_loss,
            "take_profit": signal.take_profit, "lot_size": lot_size,
            "ai_confidence": signal.confidence,
        })

        await publish(f"trades:{self.user_id}", {
            "event": "trade_opened", "trade_id": str(trade.id),
            "symbol": symbol.name, "side": side.value, "price": entry_price,
        })

        logger.info(f"[{self.user_id}] OPENED {side.value.upper()} {symbol.name} @ {entry_price} (conf: {signal.confidence:.2f})")

    async def _manage_positions(self, db: AsyncSession):
        result = await db.execute(
            select(Trade).where(
                Trade.user_id == self.user_id,
                Trade.status == OrderStatus.OPEN,
            )
        )
        trades = result.scalars().all()

        for trade in trades:
            try:
                price_data = await self.data_provider.get_current_price(
                    trade.symbol.name if hasattr(trade, "symbol") else "EURUSD"
                )
                current_price = price_data["price"]
                trade.current_price = current_price

                if trade.side == TradeSide.BUY:
                    trade.pnl = (current_price - trade.entry_price) * trade.volume - trade.commission
                    if trade.stop_loss and current_price <= trade.stop_loss:
                        await self._close_trade(db, trade, current_price, "sl")
                        continue
                    if trade.take_profit and current_price >= trade.take_profit:
                        await self._close_trade(db, trade, current_price, "tp")
                        continue
                else:
                    trade.pnl = (trade.entry_price - current_price) * trade.volume - trade.commission
                    if trade.stop_loss and current_price >= trade.stop_loss:
                        await self._close_trade(db, trade, current_price, "sl")
                        continue
                    if trade.take_profit and current_price <= trade.take_profit:
                        await self._close_trade(db, trade, current_price, "tp")
                        continue

                risk_mgr = RiskManager({"balance": 10000})
                new_sl = await risk_mgr.check_trailing_stop(
                    {"entry_price": trade.entry_price, "side": trade.side.value,
                     "stop_loss": trade.stop_loss, "trailing_stop": trade.trailing_stop,
                     "trailing_activated": trade.trailing_activated},
                    current_price
                )
                if new_sl and new_sl != trade.stop_loss:
                    trade.stop_loss = new_sl
                    if not trade.trailing_activated:
                        trade.trailing_activated = True
                    logger.info(f"[{self.user_id}] Trailing stop updated for {trade.id}")

            except Exception as e:
                logger.error(f"[{self.user_id}] Position management error: {e}")

        await db.commit()

    async def _close_trade(self, db: AsyncSession, trade: Trade, 
                          exit_price: float, reason: str):
        trade.status = OrderStatus.CLOSED
        trade.exit_price = exit_price
        trade.closed_at = datetime.utcnow()
        trade.closed_by = reason

        if trade.side == TradeSide.BUY:
            trade.pnl = (exit_price - trade.entry_price) * trade.volume - trade.commission
        else:
            trade.pnl = (trade.entry_price - exit_price) * trade.volume - trade.commission

        trade.pnl_pct = (trade.pnl / (trade.entry_price * trade.volume)) * 100 if trade.entry_price else 0

        config = await self._get_config(db)
        if config:
            config.daily_pnl = (config.daily_pnl or 0) + trade.pnl
            config.total_pnl = (config.total_pnl or 0) + trade.pnl
            if trade.pnl < 0:
                config.daily_loss = (config.daily_loss or 0) + abs(trade.pnl)

        await db.commit()

        notifier = Notifier(self.user_id)
        await notifier.send_trade_closed({
            "symbol": trade.symbol.name if hasattr(trade, "symbol") else "",
            "side": trade.side.value, "pnl": trade.pnl,
            "pnl_pct": trade.pnl_pct, "closed_by": reason,
        })

        await publish(f"trades:{self.user_id}", {
            "event": "trade_closed", "trade_id": str(trade.id),
            "pnl": trade.pnl, "reason": reason,
        })

        logger.info(f"[{self.user_id}] CLOSED {reason.upper()} P&L: ${trade.pnl:.2f}")

    async def _get_config(self, db: AsyncSession) -> Optional[BotConfig]:
        result = await db.execute(
            select(BotConfig).where(BotConfig.user_id == self.user_id)
        )
        return result.scalar_one_or_none()

    async def _get_active_strategies(self, db: AsyncSession) -> List[Strategy]:
        result = await db.execute(
            select(Strategy).where(
                Strategy.user_id == self.user_id,
                Strategy.is_active == True,
                Strategy.deleted_at.is_(None),
            ).order_by(Strategy.priority.desc())
        )
        return result.scalars().all()

    async def _get_symbols(self, db: AsyncSession, config: BotConfig) -> List[Symbol]:
        result = await db.execute(
            select(Symbol).where(
                Symbol.name.in_(config.allowed_symbols or settings.DEFAULT_SYMBOLS),
                Symbol.is_active == True,
            )
        )
        return result.scalars().all()

    async def _get_open_positions(self, db: AsyncSession) -> List[Trade]:
        result = await db.execute(
            select(Trade).where(
                Trade.user_id == self.user_id,
                Trade.status == OrderStatus.OPEN,
            )
        )
        return result.scalars().all()

    async def _get_symbol_positions(self, db: AsyncSession, symbol_id) -> int:
        result = await db.execute(
            select(func.count(Trade.id)).where(
                Trade.user_id == self.user_id,
                Trade.symbol_id == symbol_id,
                Trade.status == OrderStatus.OPEN,
            )
        )
        return result.scalar() or 0

    async def _get_account_state(self, db: AsyncSession, config: BotConfig) -> Dict[str, Any]:
        open_trades = await self._get_open_positions(db)
        return {
            "balance": config.balance,
            "equity": config.equity,
            "daily_pnl": config.daily_pnl,
            "open_positions_count": len(open_trades),
            "max_positions": config.max_positions,
        }

    async def _log_signal(self, db: AsyncSession, symbol: Symbol, 
                         strategy: Strategy, signal, price: float):
        log = SignalLog(
            user_id=self.user_id,
            strategy_id=strategy.id,
            symbol_id=symbol.id,
            signal_type=signal.type.value,
            confidence=signal.confidence,
            price=price,
            reasoning=signal.reasoning,
        )
        db.add(log)

    async def _log_health(self, db: AsyncSession, status: str, message: str):
        log = BotHealthLog(
            user_id=self.user_id,
            status=status,
            message=message,
        )
        db.add(log)

    def _quick_rsi(self, ohlcv) -> float:
        close = ohlcv["close"]
        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / (loss + 1e-10)
        return 100 - (100 / (1 + rs)).iloc[-1]
