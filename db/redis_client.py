import redis.asyncio as redis
from core.config import settings

_redis_pool = None

async def init_redis():
    global _redis_pool
    _redis_pool = redis.from_url(settings.REDIS_URL, encoding="utf-8", decode_responses=True)

async def close_redis():
    global _redis_pool
    if _redis_pool:
        await _redis_pool.close()

async def get_redis():
    return _redis_pool

async def publish(channel, message):
    r = await get_redis()
    if r:
        await r.publish(channel, str(message))

async def cache_set(key, value, ttl=300):
    r = await get_redis()
    if r:
        await r.setex(key, ttl, value)

async def cache_get(key):
    r = await get_redis()
    if r:
        return await r.get(key)
    return None
