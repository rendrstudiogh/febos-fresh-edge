"""Password hashing (bcrypt) and JWT tokens (NFR-06)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import os

import bcrypt
import jwt

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    rounds = int(os.getenv("FEBOS_BCRYPT_ROUNDS", "12"))  # tests lower this for speed
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_token(account_id: int, role: str, secret: str, ttl_hours: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(account_id), "role": role, "iat": now,
               "exp": now + timedelta(hours=ttl_hours)}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_token(token: str, secret: str) -> dict:
    return jwt.decode(token, secret, algorithms=[ALGORITHM])
