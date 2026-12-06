from uuid import uuid4

import pytest
from fastapi import HTTPException
from redis.asyncio import Redis

from app.services.rate_limit import enforce_user_minute_limit


@pytest.mark.asyncio
async def test_draft_rate_limit_allows_ten_requests_per_user(test_redis: Redis) -> None:
    user_id = str(uuid4())
    for _ in range(10):
        await enforce_user_minute_limit(test_redis, user_id)
    with pytest.raises(HTTPException) as error:
        await enforce_user_minute_limit(test_redis, user_id)
    assert error.value.status_code == 429
