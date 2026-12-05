from datetime import UTC, datetime, timedelta
from typing import Protocol

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import User

bearer = HTTPBearer(auto_error=False)


class AuthProvider(Protocol):
    def subject(self, token: str) -> str: ...


class DevAuthProvider:
    def subject(self, token: str) -> str:
        try:
            payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
            return str(payload["sub"])
        except (jwt.PyJWTError, KeyError, TypeError) as exc:
            raise HTTPException(status_code=401, detail="Invalid bearer token") from exc


def issue_token(username: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": username, "iat": now, "exp": now + timedelta(hours=8)},
        settings.jwt_secret,
        algorithm="HS256",
    )


async def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer token required")
    username = DevAuthProvider().subject(credentials.credentials)
    user = await session.scalar(select(User).where(User.username == username))
    if user is None:
        raise HTTPException(status_code=401, detail="Unknown user")
    return user
