from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from contextlib import asynccontextmanager
from loguru import logger
import asyncio, json, sys, os

from core.config import settings
from db.database import init_db
from db.redis_client import init_redis, close_redis, get_redis
from bot.scheduler import setup_scheduler

os.makedirs(settings.LOG_DIR, exist_ok=True)
logger.remove()
logger.add(sys.stdout, format="{time:HH:mm:ss} | {level} | {message}", level=settings.LOG_LEVEL)
logger.add(f"{settings.LOG_DIR}/backend.log", rotation="50 MB", retention="30 days", level="DEBUG")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION} starting...")
    await init_db()
    await init_redis()
    setup_scheduler()
    logger.info("✅ System ready")
    yield
    await close_redis()
    logger.info("👋 Shutdown complete")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from api.auth import router as auth_router
from api.bot import router as bot_router
from api.trades import router as trades_router
from api.strategies import router as strategies_router
from api.backtests import router as backtests_router
from api.reports import router as reports_router
from api.brokers import router as brokers_router
from api.calendar import router as calendar_router
from api.dashboard import router as dashboard_router

P = settings.API_PREFIX
app.include_router(auth_router,       prefix=f"{P}/auth",       tags=["Auth"])
app.include_router(bot_router,        prefix=f"{P}/bot",        tags=["Bot"])
app.include_router(trades_router,     prefix=f"{P}/trades",     tags=["Trades"])
app.include_router(strategies_router, prefix=f"{P}/strategies", tags=["Strategies"])
app.include_router(backtests_router,  prefix=f"{P}/backtests",  tags=["Backtests"])
app.include_router(reports_router,    prefix=f"{P}/reports",    tags=["Reports"])
app.include_router(brokers_router,    prefix=f"{P}/brokers",    tags=["Brokers"])
app.include_router(calendar_router,   prefix=f"{P}/calendar",   tags=["Calendar"])
app.include_router(dashboard_router,  prefix=f"{P}/dashboard",  tags=["Dashboard"])

class WSManager:
    def __init__(self):
        self.connections = {}

    async def connect(self, ws, uid):
        await ws.accept()
        self.connections.setdefault(uid, []).append(ws)

    def disconnect(self, ws, uid):
        if uid in self.connections and ws in self.connections[uid]:
            self.connections[uid].remove(ws)

    async def broadcast(self, uid, msg):
        for ws in list(self.connections.get(uid, [])):
            try:
                await ws.send_json(msg)
            except:
                self.disconnect(ws, uid)

manager = WSManager()

@app.websocket("/ws/{user_id}")
async def ws_endpoint(websocket: WebSocket, user_id: str):
    await manager.connect(websocket, user_id)
    redis = get_redis()

    async def listener():
        if redis:
            pub = redis.pubsub()
            await pub.subscribe(f"trades:{user_id}", f"health:{user_id}")
            async for msg in pub.listen():
                if msg["type"] == "message":
                    try:
                        data = json.loads(msg["data"]) if isinstance(msg["data"], str) else msg["data"]
                        await manager.broadcast(user_id, data)
                    except:
                        pass

    task = asyncio.create_task(listener())
    try:
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        task.cancel()
        manager.disconnect(websocket, user_id)

@app.get("/health", include_in_schema=False)
async def health():
    return {"status": "ok", "version": settings.APP_VERSION, "demo_mode": settings.DEMO_MODE}

@app.get("/")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "docs": "/api/docs" if settings.DEBUG else None,
    }
