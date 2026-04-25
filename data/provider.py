import asyncio
from typing import Dict, Any, List
from datetime import datetime
import pandas as pd
import numpy as np
from loguru import logger

class DataProvider:
    def __init__(self, demo_mode: bool = True):
        self.demo_mode = demo_mode
        self._price_cache = {}
        self._ohlcv_cache = {}

    async def get_current_price(self, symbol: str) -> Dict[str, Any]:
        return self._generate_demo_price(symbol)

    async def get_ohlcv(self, symbol: str, timeframe: str = "5m", limit: int = 500) -> pd.DataFrame:
        return self._generate_demo_ohlcv(symbol, limit)

    async def get_multiple_prices(self, symbols: List[str]) -> Dict[str, Dict[str, Any]]:
        tasks = [self.get_current_price(s) for s in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        return {s: r if not isinstance(r, Exception) else None for s, r in zip(symbols, results)}

    def _generate_demo_price(self, symbol: str) -> Dict[str, Any]:
        import random
        base_prices = {
            "EURUSD": 1.0850, "GBPUSD": 1.2700, "USDJPY": 151.50,
            "AUDUSD": 0.6550, "BTCUSDT": 67500.0, "ETHUSDT": 3550.0,
            "XAUUSD": 2350.0, "US30": 38500.0,
        }
        base = base_prices.get(symbol, 100.0)
        drift = random.gauss(0, base * 0.0002)
        price = base + drift
        spread = base * 0.0001
        return {
            "symbol": symbol, "price": round(price, 5),
            "bid": round(price - spread/2, 5), "ask": round(price + spread/2, 5),
            "spread": round(spread, 5), "timestamp": datetime.utcnow().isoformat(),
            "volume_24h": random.uniform(1e6, 5e7), "change_24h": random.uniform(-2.0, 2.0),
        }

    def _generate_demo_ohlcv(self, symbol: str, limit: int = 500) -> pd.DataFrame:
        import random
        base_prices = {"EURUSD": 1.0850, "GBPUSD": 1.2700, "USDJPY": 151.50,
            "BTCUSDT": 67500.0, "ETHUSDT": 3550.0, "XAUUSD": 2350.0}
        base = base_prices.get(symbol, 100.0)
        volatility = base * 0.0003
        dates = pd.date_range(end=datetime.utcnow(), periods=limit, freq="5min")
        prices = [base]
        for _ in range(limit - 1):
            prices.append(prices[-1] + random.gauss(0, volatility))
        data = []
        for i, price in enumerate(prices):
            high = price + abs(random.gauss(0, volatility * 0.5))
            low = price - abs(random.gauss(0, volatility * 0.5))
            open_p = prices[max(0, i-1)] if i > 0 else price
            data.append({
                "timestamp": dates[i], "open": round(open_p, 5),
                "high": round(high, 5), "low": round(low, 5),
                "close": round(price, 5), "volume": round(random.uniform(100, 10000), 2),
            })
        df = pd.DataFrame(data)
        df.set_index("timestamp", inplace=True)
        return df

    async def get_news(self, symbol: str, limit: int = 5) -> List[str]:
        return []

    async def get_economic_events(self, currency: str, hours_ahead: int = 4) -> List[Dict[str, Any]]:
        return []
