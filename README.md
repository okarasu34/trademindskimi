# 🤖 TradeMinds AI Trading Bot v2.0

**Demo-mode autonomous trading system** with AI-powered analysis, multi-strategy support, and comprehensive risk management.

## 🚀 Quick Start

```bash
# 1. Clone and setup
cd trademinds_bot
cp .env.example .env
# Edit .env with your settings

# 2. Install dependencies
pip install -r requirements.txt

# 3. Setup database (PostgreSQL + Redis required)
# Or use Docker: docker-compose up -d

# 4. Run
uvicorn main:app --reload
```

## 📁 Project Structure

```
trademinds_bot/
├── main.py                 # FastAPI app entry
├── core/
│   ├── config.py           # Settings & env vars
│   └── middleware.py       # Security & logging
├── db/
│   ├── models.py           # SQLAlchemy models
│   ├── database.py         # DB connection
│   └── redis_client.py     # Redis pub/sub
├── api/
│   ├── auth.py             # Authentication
│   ├── bot.py              # Bot control API
│   ├── strategies.py       # Strategy CRUD
│   ├── trades.py           # Trade history
│   └── dashboard.py        # Analytics
├── bot/
│   ├── trading_bot.py      # Core engine
│   └── scheduler.py        # APScheduler jobs
├── strategies/
│   └── __init__.py         # 4 built-in strategies
├── services/
│   └── ai_engine.py        # Claude AI integration
├── risk/
│   └── manager.py          # Risk validation
├── data/
│   └── provider.py         # Market data (demo/live)
└── notifications/
    └── notifier.py         # Telegram + WebSocket
```

## 🧠 Built-in Strategies

| Strategy | Type | Best For |
|----------|------|----------|
| Trend Following Pro | EMA Crossover + ADX | Forex, Indices |
| Momentum Burst | RSI + MACD + Volume | Crypto, Stocks |
| Mean Reversion Elite | Bollinger + Stochastic | Commodities |
| Breakout Scalper | Range Breakout | Forex, Crypto |

## 🔒 Safety Features

- **Demo Mode**: All trades simulated, no real money
- **Daily Loss Limit**: Auto-stop at 5% daily loss
- **Max Positions**: Configurable cap (default 5)
- **Risk/Reward**: Minimum 1:1.5 required
- **AI Confidence**: Minimum 65% threshold
- **Correlation Check**: Reduces size for correlated pairs
- **Trailing Stops**: Auto-activate at 1.5R profit

## 📡 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/bot/start` | POST | Start trading bot |
| `/api/v1/bot/stop` | POST | Stop trading bot |
| `/api/v1/bot/config` | GET/PUT | Bot configuration |
| `/api/v1/strategies` | GET/POST | List/Create strategies |
| `/api/v1/trades` | GET | Trade history |
| `/api/v1/trades/open` | GET | Open positions |
| `/api/v1/dashboard/summary` | GET | Dashboard data |
| `/ws/{user_id}` | WS | Real-time updates |

## 🎯 Demo Mode

In demo mode:
- Prices are realistic random walk simulations
- All trades execute instantly
- P&L calculated with 0.1% commission
- No real money at risk

Switch to live mode by setting `DEMO_MODE=false` and configuring exchange API keys.

## 📝 License

MIT License - Demo/Experimental use only. Not financial advice.
