from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from .config import settings

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "dineflow-api"
JWT_AUDIENCE = "dineflow-client"
_password_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)


def hash_password(password: str) -> str:
    """Hash staff passwords with Argon2id using argon2-cffi defaults."""
    if len(password) < 12:
        raise ValueError("Passwords must contain at least 12 characters")
    return _password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _password_hasher.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, TypeError):
        return False


def create_access_token(subject: str, role: str, restaurant_id: int | None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "role": role,
        "restaurant_id": restaurant_id,
        "token_type": "access",
        "jti": str(uuid4()),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["sub", "role", "jti", "iat", "nbf", "exp", "iss", "aud"]},
            leeway=5,
        )
        if payload.get("token_type") != "access":
            raise ValueError("Invalid token type")
        return payload
    except (jwt.InvalidTokenError, TypeError) as exc:
        raise ValueError("Invalid or expired access token") from exc
