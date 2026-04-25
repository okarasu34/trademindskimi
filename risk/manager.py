from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from loguru import logger

@dataclass
class RiskCheck:
    passed: bool
    reason: str
    adjusted_size: Optional[float] = None
    adjusted_sl: Optional[float] = None
    adjusted_tp: Optional[float] = None

class RiskManager:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.daily_pnl = config.get("daily_pnl", 0.0)
        self.balance = config.get("balance", 10000.0)
        self.max_daily_loss = self.balance * config.get("max_daily_loss_pct", 0.05)
        self.risk_per_trade = config.get("risk_per_trade_pct", 0.02)
        self.max_positions = config.get("max_positions", 5)
        self.max_positions_per_symbol = config.get("max_positions_per_symbol", 1)

    async def validate_trade(self, signal, symbol, current_price,
        open_positions, open_positions_count, symbol_positions_count):

        if self.daily_pnl < -self.max_daily_loss:
            return RiskCheck(False, f"Daily loss limit reached")
        if open_positions_count >= self.max_positions:
            return RiskCheck(False, f"Max positions: {open_positions_count}")
        if symbol_positions_count >= self.max_positions_per_symbol:
            return RiskCheck(False, f"Max positions for {symbol}")

        confidence = signal.get("confidence", 0)
        if confidence < self.config.get("ai_min_confidence", 0.65):
            return RiskCheck(False, f"Confidence too low: {confidence}")

        entry = signal.get("entry_price", current_price)
        sl = signal.get("stop_loss")
        tp = signal.get("take_profit")
        if sl and tp:
            risk = abs(entry - sl)
            reward = abs(tp - entry)
            if risk > 0:
                rr = reward / risk
                if rr < 1.0:
                    return RiskCheck(False, f"R:R too low: {rr:.2f}")

        risk_amount = self.balance * self.risk_per_trade * confidence
        if sl:
            stop_distance = abs(entry - sl)
            lot_size = risk_amount / stop_distance if stop_distance > 0 else self.balance * 0.0002
        else:
            lot_size = self.balance * 0.0002
        lot_size = min(lot_size, self.balance * 0.1)

        if self._check_correlation(symbol, open_positions):
            lot_size *= 0.5
        if abs(self.daily_pnl) > self.max_daily_loss * 0.7:
            lot_size *= 0.5

        return RiskCheck(True, "Passed", round(lot_size, 4), sl, tp)

    def _check_correlation(self, symbol, open_positions):
        correlated = {
            "EURUSD": ["GBPUSD", "AUDUSD", "NZDUSD"],
            "GBPUSD": ["EURUSD", "AUDUSD"],
            "USDJPY": ["USDCHF"],
            "XAUUSD": ["XAGUSD"],
            "BTCUSDT": ["ETHUSDT"],
        }
        for pos in open_positions:
            ps = pos.get("symbol", "")
            if ps in correlated.get(symbol, []) or symbol in correlated.get(ps, []):
                return True
        return False

    async def check_trailing_stop(self, trade, current_price):
        entry = trade.get("entry_price", 0)
        side = trade.get("side", "")
        trailing_stop = trade.get("trailing_stop")
        trailing_activated = trade.get("trailing_activated", False)

        if not entry or not side:
            return None

        if side == "buy":
            profit_r = (current_price - entry) / abs(entry - trade.get("stop_loss", entry))
            if profit_r >= 1.5 and not trailing_activated:
                return max(entry + (current_price - entry) * 0.3, trade.get("stop_loss", 0))
            elif trailing_activated and trailing_stop:
                return max(current_price - (current_price - entry) * 0.3, trailing_stop)

        elif side == "sell":
            profit_r = (entry - current_price) / abs(entry - trade.get("stop_loss", entry))
            if profit_r >= 1.5 and not trailing_activated:
                return min(entry - (entry - current_price) * 0.3, trade.get("stop_loss", float("inf")))
            elif trailing_activated and trailing_stop:
                return min(current_price + (entry - current_price) * 0.3, trailing_stop)

        return None

    async def calculate_daily_stats(self, trades):
        if not trades:
            return {"total_trades": 0, "win_rate": 0, "pnl": 0, "drawdown": 0}

        pnls = [t.get("pnl", 0) or 0 for t in trades]
        wins = sum(1 for p in pnls if p > 0)

        equity = 0
        peak = 0
        max_dd = 0
        for p in pnls:
            equity += p
            peak = max(peak, equity)
            dd = (peak - equity) / max(peak, 1) * 100
            max_dd = max(max_dd, dd)

        gross_profit = sum(p for p in pnls if p > 0)
        gross_loss = abs(sum(p for p in pnls if p < 0))

        return {
            "total_trades": len(trades),
            "win_rate": wins / len(trades) * 100,
            "pnl": sum(pnls),
            "drawdown": max_dd,
            "avg_trade": sum(pnls) / len(pnls),
            "profit_factor": gross_profit / gross_loss if gross_loss > 0 else float("inf"),
        }
