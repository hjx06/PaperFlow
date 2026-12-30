from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import settings

hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Argon2 为每次哈希生成随机盐，数据库只保存编码结果。"""
    return hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def signing_key() -> str:
    key = settings.jwt_secret.get_secret_value()
    if len(key) < 32:
        raise RuntimeError("JWT 密钥未配置或过短")
    return key


def create_token(user_id: int, sid: str = "") -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "sid": sid,
            "jti": uuid4().hex,
            "iat": now,
            "exp": now + timedelta(minutes=settings.token_minutes),
        },
        signing_key(),
        algorithm="HS256",
    )


def decode_access(token: str) -> tuple[int, str]:
    """限定算法和必填声明，权限由数据库实时判定。"""
    claims = jwt.decode(
        token,
        signing_key(),
        algorithms=["HS256"],
        options={"require": ["exp", "iat", "sub", "sid"]},
    )
    return int(claims["sub"]), claims["sid"]


def decode_token(token: str) -> int:
    return decode_access(token)[0]
