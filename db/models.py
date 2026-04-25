import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey, Enum, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import declarative_base, relationship
import enum

Base = declarative_base()

class BotStatus(str, enum.Enum):
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"

class StrategyType(str, enum.Enum):
    TREND_FOLLOWING = "trend_following"
    MOMENTUM = "momentum"
    MEAN_REVERSION = "mean_reversion"
    SENTIMENT = "sentiment"
    NEWS_BASED = "news_based"
    BREAKOUT = "breakout"
    CUSTOM = "custom"

class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"
    ERROR = "error"

class MarketType(str, enum.Enum):
    FOREX = "forex"
    CRYPTO = "crypto"
    COMMODITY = "commodity"
    STOCK = "stock"
    INDEX = "index"

class TradeSide(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"

class TradeMode(str, enum.Enum):
    SPOT = "spot"
    MARGIN = "margin"
    FUTURES = "futures"

class SignalType(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    CLOSE = "close"

class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(100))
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    bot_configs = relationship("BotConfig", back_populates="user")
    strategies = relationship("Strategy", back_populates="user")
    trades = relationship("Trade", back_populates="user")

class BotConfig(Base):
    __tablename__ = "bot_configs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    status = Column(Enum(BotStatus), default=BotStatus.STOPPED)
    is_demo = Column(Boolean, default=True)
    balance = Column(Float, default=10000.0)
    equity = Column(Float, default=10000.0)
    daily_pnl = Column(Float, default=0.0)
    daily_loss = Column(Float, default=0.0)
    total_pnl = Column(Float, default=0.0)
    risk_per_trade_pct = Column(Float, default=0.02)
    max_daily_loss_pct = Column(Float, default=0.05)
    max_positions = Column(Integer, default=5)
    max_positions_per_symbol = Column(Integer, default=1)
    leverage = Column(Float, default=1.0)
    allowed_markets = Column(ARRAY(String), default=["forex", "crypto"])
    allowed_symbols = Column(ARRAY(String), default=["EURUSD", "BTCUSDT"])
    ai_enabled = Column(Boolean, default=True)
    ai_min_confidence = Column(Float, default=0.65)
    ai_model = Column(String, default="claude-3-5-sonnet-20241022")
    scan_interval_seconds = Column(Integer, default=60)
    last_scan_at = Column(DateTime)
    last_trade_at = Column(DateTime)
    error_count = Column(Integer, default=0)
    max_errors = Column(Integer, default=10)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)
    user = relationship("User", back_populates="bot_configs")
    __table_args__ = (Index("ix_bot_config_user_status", "user_id", "status"),)

class Strategy(Base):
    __tablename__ = "strategies"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    strategy_type = Column(Enum(StrategyType), nullable=False)
    markets = Column(ARRAY(String), default=list)
    symbols = Column(ARRAY(String), default=list)
    parameters = Column(JSON, default=dict)
    ai_system_prompt = Column(Text)
    use_ai_overlay = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    is_builtin = Column(Boolean, default=False)
    priority = Column(Integer, default=0)
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    win_rate = Column(Float)
    total_pnl = Column(Float, default=0.0)
    max_drawdown = Column(Float)
    sharpe_ratio = Column(Float)
    profit_factor = Column(Float)
    expectancy = Column(Float)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("strategies.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)
    deleted_at = Column(DateTime)
    user = relationship("User", back_populates="strategies")
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_user_strategy_name"),
        Index("ix_strategy_user_active", "user_id", "is_active", "deleted_at"),
    )

class Symbol(Base):
    __tablename__ = "symbols"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(20), nullable=False, unique=True, index=True)
    display_name = Column(String(50))
    market_type = Column(Enum(MarketType), nullable=False)
    pip_value = Column(Float, default=0.0001)
    point_value = Column(Float, default=0.00001)
    contract_size = Column(Float, default=100000.0)
    min_lot = Column(Float, default=0.01)
    max_lot = Column(Float, default=100.0)
    lot_step = Column(Float, default=0.01)
    trading_start_utc = Column(String(5), default="00:00")
    trading_end_utc = Column(String(5), default="23:59")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Trade(Base):
    __tablename__ = "trades"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    strategy_id = Column(UUID(as_uuid=True), ForeignKey("strategies.id"), nullable=True)
    symbol_id = Column(UUID(as_uuid=True), ForeignKey("symbols.id"), nullable=False)
    side = Column(Enum(TradeSide), nullable=False)
    status = Column(Enum(OrderStatus), default=OrderStatus.PENDING)
    trade_mode = Column(Enum(TradeMode), default=TradeMode.SPOT)
    entry_price = Column(Float)
    exit_price = Column(Float)
    current_price = Column(Float)
    lot_size = Column(Float, default=0.01)
    volume = Column(Float)
    stop_loss = Column(Float)
    take_profit = Column(Float)
    trailing_stop = Column(Float)
    trailing_activated = Column(Boolean, default=False)
    pnl = Column(Float, default=0.0)
    pnl_pct = Column(Float, default=0.0)
    commission = Column(Float, default=0.0)
    swap = Column(Float, default=0.0)
    currency = Column(String(3), default="USD")
    ai_reasoning = Column(Text)
    ai_confidence = Column(Float)
    ai_model = Column(String)
    signals_used = Column(JSON, default=list)
    strategy_params = Column(JSON, default=dict)
    news_context = Column(JSON, default=list)
    market_context = Column(JSON, default=dict)
    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime)
    closed_by = Column(String(20))
    broker_order_id = Column(String(100))
    broker = Column(String(50), default="demo")
    user = relationship("User", back_populates="trades")
    __table_args__ = (
        Index("ix_trade_user_status", "user_id", "status"),
        Index("ix_trade_symbol_status", "symbol_id", "status"),
    )

class SignalLog(Base):
    __tablename__ = "signal_logs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    strategy_id = Column(UUID(as_uuid=True), ForeignKey("strategies.id"))
    symbol_id = Column(UUID(as_uuid=True), ForeignKey("symbols.id"))
    signal_type = Column(Enum(SignalType), nullable=False)
    confidence = Column(Float)
    price = Column(Float)
    indicators = Column(JSON, default=dict)
    reasoning = Column(Text)
    executed = Column(Boolean, default=False)
    trade_id = Column(UUID(as_uuid=True), ForeignKey("trades.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class BotHealthLog(Base):
    __tablename__ = "bot_health_logs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    status = Column(String(20))
    message = Column(Text)
    error_trace = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class EconomicEvent(Base):
    __tablename__ = "economic_events"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    currency = Column(String(3), nullable=False)
    impact = Column(String(10))
    forecast = Column(String(50))
    previous = Column(String(50))
    actual = Column(String(50))
    event_time = Column(DateTime, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
