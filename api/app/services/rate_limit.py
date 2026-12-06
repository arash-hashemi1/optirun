from fastapi import HTTPException
from redis.asyncio import Redis


async def enforce_user_minute_limit(redis: Redis, user_id: str, limit: int = 10) -> None:
    key = f"agent:draft:rate:{user_id}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 60)
    if count > limit:
        raise HTTPException(status_code=429, detail="Draft limit reached; try again in a minute")
