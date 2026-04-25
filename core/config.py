from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import List, Optional

class Settings(BaseSettings):
    APP_NAME: str = "TradeMinds AI Trading Bot"
    APP_VERSION: str = "2.0.0-demo"
    DEBUG: bool = False
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "change-me-in-production"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost/trademinds"
    REDIS_URL: str = "redis://localhost:6379/0"
    ANTHROPIC_API_KEY: Optional[str] = None
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-20241022"
    ANTHROPIC_MAX_TOKENS: int = 2048
    AI_ENABLED: bool = True
    AI_MIN_CONFIDENCE: float = 0.65
    DEMO_MODE: bool = True
    DEFAULT_BALANCE: float = 10000.0
    MAX_POSITIONS: int = 5
    MAX_POSITIONS_PER_SYMBOL: int = 1
    RISK_PER_TRADE_PCT: float = 0.02
    MAX_DAILY_LOSS_PCT: float = 0.05
    DEFAULT_LEVERAGE: float = 1.0
    ALLOWED_MARKETS: List[str] = ["forex", "crypto", "commodity", "stock", "index"]
    DEFAULT_SYMBOLS: List[str] = ["EURUSD", "GBPUSD", "USDJPY", "BTCUSDT", "ETHUSDT", "XAUUSD"]
    SCAN_INTERVAL_SECONDS: int = 60
    HEALTH_CHECK_INTERVAL_SECONDS: int = 60
    CALENDAR_REFRESH_MINUTES: int = 5
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_CHAT_ID: Optional[str] = None
    EMAIL_ENABLED: bool = False
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "./logs"
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    class Config:
        env_file = ".env"
        case_sensitive = True

@lru_cache()
def get_settings():
    return Settings()

settings = get_settings()
