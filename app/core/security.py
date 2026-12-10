"""Пароли и JWT."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings
from app.core.errors import Unauthorized


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_token(settings: Settings, user_id: int, kind: str, ttl: int) -> tuple[str, str]:
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "kind": kind,
        "jti": jti,
        "exp": datetime.now(UTC) + timedelta(seconds=ttl),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256"), jti


def decode_token(settings: Settings, token: str, kind: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise Unauthorized("Неверный или просроченный токен") from exc
    if payload.get("kind") != kind:
        raise Unauthorized("Не тот тип токена")
    return payload
