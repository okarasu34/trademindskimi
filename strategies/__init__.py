from typing import Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import numpy as np
import pandas as pd

class SignalType(Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE = "close"

@dataclass
class Signal:
    type: SignalType
    confidence: float
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    lot_size_pct: float = 0.0
    reasoning: str = ""
    key_factors: list = None
    risk_level: str = "medium"
    expected_duration_hours: float = 24.0
    metadata: Dict[str, Any] = None
    timestamp: datetime = None

    def __post_init__(self):
        if self.key_factors is None:
            self.key_factors = []
        if self.metadata is None:
            self.metadata = {}
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()

class BaseStrategy:
    def __init__(self, name: str, params: Dict[str, Any]):
        self.name = name
        self.params = params

    async def analyze(self, df: pd.DataFrame, current_price: float, 
                     account_info: Dict[str, Any]) -> Signal:
        raise NotImplementedError

    def _calculate_atr(self, df: pd.DataFrame, period: int = 14) -> float:
        high_low = df['high'] - df['low']
        high_close = np.abs(df['high'] - df['close'].shift())
        low_close = np.abs(df['low'] - df['close'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = np.max(ranges, axis=1)
        return true_range.rolling(period).mean().iloc[-1]

    def _calculate_rsi(self, series: pd.Series, period: int = 14) -> float:
        delta = series.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        rs = gain / (loss + 1e-10)
        return 100 - (100 / (1 + rs)).iloc[-1]

    def _calculate_ema(self, series: pd.Series, span: int) -> pd.Series:
        return series.ewm(span=span, adjust=False).mean()

    def _calculate_macd(self, series: pd.Series, fast: int = 12, 
                       slow: int = 26, signal: int = 9) -> tuple:
        ema_fast = self._calculate_ema(series, fast)
        ema_slow = self._calculate_ema(series, slow)
        macd_line = ema_fast - ema_slow
        signal_line = self._calculate_ema(macd_line, signal)
        histogram = macd_line - signal_line
        return macd_line.iloc[-1], signal_line.iloc[-1], histogram.iloc[-1]

    def _calculate_bollinger(self, series: pd.Series, period: int = 20, 
                            std_dev: float = 2.0) -> tuple:
        sma = series.rolling(period).mean()
        std = series.rolling(period).std()
        upper = sma + (std * std_dev)
        lower = sma - (std * std_dev)
        return upper.iloc[-1], sma.iloc[-1], lower.iloc[-1]

    def _calculate_stochastic(self, high: pd.Series, low: pd.Series, 
                             close: pd.Series, k_period: int = 14, 
                             d_period: int = 3) -> tuple:
        lowest_low = low.rolling(k_period).min()
        highest_high = high.rolling(k_period).max()
        k = 100 * ((close - lowest_low) / (highest_high - lowest_low))
        d = k.rolling(d_period).mean()
        return k.iloc[-1], d.iloc[-1]


class TrendFollowingStrategy(BaseStrategy):
    async def analyze(self, df: pd.DataFrame, current_price: float,
                     account_info: Dict[str, Any]) -> Signal:
        params = self.params
        close = df['close']

        ema_fast = self._calculate_ema(close, params.get('ema_fast', 21))
        ema_slow = self._calculate_ema(close, params.get('ema_slow', 50))
        ema_trend = self._calculate_ema(close, params.get('ema_trend', 200))

        rsi = self._calculate_rsi(close, 14)
        atr = self._calculate_atr(df)

        ema_fast_val = ema_fast.iloc[-1]
        ema_slow_val = ema_slow.iloc[-1]
        ema_trend_val = ema_trend.iloc[-1]

        trend_up = ema_fast_val > ema_slow_val > ema_trend_val
        trend_down = ema_fast_val < ema_slow_val < ema_trend_val

        volatility = atr / current_price
        if volatility < 0.0005:
            return Signal(SignalType.HOLD, 0.0, reasoning="Low volatility")

        adx = params.get('adx_threshold', 25)
        trend_strength = abs(ema_fast_val - ema_slow_val) / atr * 10

        if trend_strength < adx / 2:
            return Signal(SignalType.HOLD, 0.0, reasoning="Weak trend")

        min_conf = params.get('min_confidence', 0.70)

        if trend_up and rsi < params.get('rsi_max', 65):
            confidence = min(0.95, trend_strength / 50 + (65 - rsi) / 100)
            if confidence >= min_conf:
                sl = current_price - atr * 2
                tp = current_price + atr * 4
                return Signal(
                    SignalType.BUY, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02),
                    f"Uptrend: EMA21>50>200, RSI={rsi:.1f}",
                    ["ema_crossover", "trend_aligned"],
                    "medium", 24.0,
                    {"ema_fast": ema_fast_val, "rsi": rsi, "atr": atr}
                )

        if trend_down and rsi > params.get('rsi_min', 40):
            confidence = min(0.95, trend_strength / 50 + (rsi - 40) / 100)
            if confidence >= min_conf:
                sl = current_price + atr * 2
                tp = current_price - atr * 4
                return Signal(
                    SignalType.SELL, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02),
                    f"Downtrend: EMA21<50<200, RSI={rsi:.1f}",
                    ["ema_crossover", "trend_aligned"],
                    "medium", 24.0,
                    {"ema_fast": ema_fast_val, "rsi": rsi, "atr": atr}
                )

        return Signal(SignalType.HOLD, 0.0, reasoning="No clear trend")


class MomentumStrategy(BaseStrategy):
    async def analyze(self, df: pd.DataFrame, current_price: float,
                     account_info: Dict[str, Any]) -> Signal:
        params = self.params
        close = df['close']
        volume = df.get('volume', pd.Series([1] * len(df)))

        rsi = self._calculate_rsi(close, params.get('rsi_length', 14))
        macd, signal, hist = self._calculate_macd(
            close, params.get('macd_fast', 12),
            params.get('macd_slow', 26), params.get('macd_signal', 9)
        )

        vol_sma = volume.rolling(params.get('volume_ma_period', 20)).mean()
        vol_ratio = volume.iloc[-1] / (vol_sma.iloc[-1] + 1e-10)
        atr = self._calculate_atr(df)

        min_conf = params.get('min_confidence', 0.75)
        vol_min = params.get('volume_ratio_min', 1.5)

        if (rsi > params.get('rsi_buy_threshold', 55) and 
            macd > signal and hist > 0 and vol_ratio > vol_min):
            confidence = min(0.95, (rsi - 55) / 30 + vol_ratio / 5 + abs(hist) / 10)
            if confidence >= min_conf:
                sl = current_price - atr * 1.5
                tp = current_price + atr * 2.25
                return Signal(
                    SignalType.BUY, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02) * confidence,
                    f"Momentum: RSI={rsi:.1f}, MACD={hist:.4f}, Vol={vol_ratio:.2f}x",
                    ["rsi_momentum", "macd_bullish", "volume_spike"],
                    "medium", 12.0,
                    {"rsi": rsi, "macd": macd, "hist": hist, "vol_ratio": vol_ratio}
                )

        if (rsi < params.get('rsi_sell_threshold', 45) and 
            macd < signal and hist < 0 and vol_ratio > vol_min):
            confidence = min(0.95, (45 - rsi) / 30 + vol_ratio / 5 + abs(hist) / 10)
            if confidence >= min_conf:
                sl = current_price + atr * 1.5
                tp = current_price - atr * 2.25
                return Signal(
                    SignalType.SELL, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02) * confidence,
                    f"Momentum: RSI={rsi:.1f}, MACD={hist:.4f}, Vol={vol_ratio:.2f}x",
                    ["rsi_momentum", "macd_bearish", "volume_spike"],
                    "medium", 12.0,
                    {"rsi": rsi, "macd": macd, "hist": hist, "vol_ratio": vol_ratio}
                )

        return Signal(SignalType.HOLD, 0.0, reasoning="No momentum")


class MeanReversionStrategy(BaseStrategy):
    async def analyze(self, df: pd.DataFrame, current_price: float,
                     account_info: Dict[str, Any]) -> Signal:
        params = self.params
        close = df['close']
        high = df['high']
        low = df['low']

        upper, sma, lower = self._calculate_bollinger(
            close, params.get('bb_period', 20), params.get('bb_std', 2.5)
        )

        bb_range = upper - lower
        bb_position = (current_price - lower) / (bb_range + 1e-10)

        stoch_k, stoch_d = self._calculate_stochastic(
            high, low, close, params.get('stoch_rsi_length', 14), 3
        )

        mean_period = params.get('mean_period', 50)
        mean_price = close.rolling(mean_period).mean().iloc[-1]
        deviation = (current_price - mean_price) / mean_price * 100
        atr = self._calculate_atr(df)

        min_conf = params.get('min_confidence', 0.68)
        bb_buy = params.get('bb_position_buy', 0.15)
        bb_sell = params.get('bb_position_sell', 0.85)

        if bb_position < bb_buy and stoch_k < params.get('stoch_oversold', 20):
            confidence = min(0.95, (bb_buy - bb_position) / bb_buy * 0.5 + (20 - stoch_k) / 20 * 0.5)
            if confidence >= min_conf:
                sl = current_price - atr * 1.5
                tp = mean_price
                return Signal(
                    SignalType.BUY, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02) * 0.8,
                    f"MeanRev: BB%={bb_position:.3f}, Stoch={stoch_k:.1f}",
                    ["bb_oversold", "stoch_oversold"],
                    "medium", params.get('max_holding_hours', 72),
                    {"bb_position": bb_position, "stoch_k": stoch_k, "deviation": deviation}
                )

        if bb_position > bb_sell and stoch_k > params.get('stoch_overbought', 80):
            confidence = min(0.95, (bb_position - bb_sell) / (1 - bb_sell) * 0.5 + (stoch_k - 80) / 20 * 0.5)
            if confidence >= min_conf:
                sl = current_price + atr * 1.5
                tp = mean_price
                return Signal(
                    SignalType.SELL, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02) * 0.8,
                    f"MeanRev: BB%={bb_position:.3f}, Stoch={stoch_k:.1f}",
                    ["bb_overbought", "stoch_overbought"],
                    "medium", params.get('max_holding_hours', 72),
                    {"bb_position": bb_position, "stoch_k": stoch_k, "deviation": deviation}
                )

        return Signal(SignalType.HOLD, 0.0, reasoning="No mean reversion")


class BreakoutStrategy(BaseStrategy):
    async def analyze(self, df: pd.DataFrame, current_price: float,
                     account_info: Dict[str, Any]) -> Signal:
        params = self.params
        lookback = params.get('lookback_hours', 4)
        lookback_bars = lookback * 12

        if len(df) < lookback_bars:
            return Signal(SignalType.HOLD, 0.0, reasoning="Insufficient data")

        recent = df.tail(lookback_bars)
        high_range = recent['high'].max()
        low_range = recent['low'].min()
        range_size = high_range - low_range

        atr = self._calculate_atr(df)
        threshold = params.get('breakout_threshold', 0.5)
        breakout_size = atr * threshold

        min_conf = params.get('min_confidence', 0.68)

        if current_price > high_range + breakout_size:
            confidence = min(0.95, (current_price - high_range) / breakout_size * 0.5 + 0.5)
            if confidence >= min_conf:
                sl = low_range
                tp = current_price + range_size
                return Signal(
                    SignalType.BUY, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02),
                    f"Breakout above {high_range:.5f}",
                    ["breakout_high", "range_expansion"],
                    "high", params.get('holding_max_minutes', 120) / 60,
                    {"high_range": high_range, "low_range": low_range, "range_size": range_size}
                )

        if current_price < low_range - breakout_size:
            confidence = min(0.95, (low_range - current_price) / breakout_size * 0.5 + 0.5)
            if confidence >= min_conf:
                sl = high_range
                tp = current_price - range_size
                return Signal(
                    SignalType.SELL, confidence, current_price, sl, tp,
                    params.get('max_risk_per_trade', 0.02),
                    f"Breakout below {low_range:.5f}",
                    ["breakout_low", "range_expansion"],
                    "high", params.get('holding_max_minutes', 120) / 60,
                    {"high_range": high_range, "low_range": low_range, "range_size": range_size}
                )

        return Signal(SignalType.HOLD, 0.0, reasoning="No breakout")


STRATEGY_REGISTRY = {
    "trend_following": TrendFollowingStrategy,
    "momentum": MomentumStrategy,
    "mean_reversion": MeanReversionStrategy,
    "breakout": BreakoutStrategy,
}

def create_strategy(strategy_type: str, name: str, params: Dict[str, Any]) -> BaseStrategy:
    strategy_class = STRATEGY_REGISTRY.get(strategy_type)
    if not strategy_class:
        raise ValueError(f"Unknown strategy: {strategy_type}")
    return strategy_class(name, params)
