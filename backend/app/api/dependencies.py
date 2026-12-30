from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.db.session import get_session
from app.models.user import User
from app.repositories.users import find_user


async def current_user(
    auth: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    session: AsyncSession = Depends(get_session),
) -> User:
    try:
        user_id = decode_token(auth.credentials)
    except (InvalidTokenError, ValueError):
        raise HTTPException(401, "登录凭证无效") from None
    user = await find_user(session, user_id)
    if not user or not user.is_active:
        raise HTTPException(403, "账号不可用")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "权限不足")
    return user
