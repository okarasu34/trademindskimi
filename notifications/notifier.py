from typing import Dict, Any
from datetime import datetime
from loguru import logger
from core.config import settings

class Notifier:
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.channels = []
        if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
            self.channels.append("telegram")
        self.channels.append("websocket")

    async def send_trade_opened(self, trade: Dict[str, Any]):
        msg = f"🟢 TRADE: {trade.get('symbol')} {trade.get('side','').upper()} @ {trade.get('entry_price')}"
        await self._send(msg, "trade")

    async def send_trade_closed(self, trade: Dict[str, Any]):
        pnl = trade.get('pnl', 0)
        emoji = "🟢" if pnl > 0 else "🔴"
        msg = f"{emoji} CLOSED: {trade.get('symbol')} P&L ${pnl:.2f}"
        await self._send(msg, "trade")

    async def send_risk_alert(self, alert_type: str, message: str):
        await self._send(f"⚠️ {alert_type}: {message}", "risk")

    async def _send(self, message: str, msg_type: str):
        for channel in self.channels:
            try:
                if channel == "telegram":
                    await self._send_telegram(message)
                elif channel == "websocket":
                    await self._send_websocket(message, msg_type)
            except Exception as e:
                logger.error(f"Notify error: {e}")

    async def _send_telegram(self, message: str):
        import aiohttp
        url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": message})

    async def _send_websocket(self, message: str, msg_type: str):
        from db.redis_client import publish
        await publish(f"trades:{self.user_id}", {
            "type": msg_type, "message": message, "timestamp": datetime.utcnow().isoformat()
        })
