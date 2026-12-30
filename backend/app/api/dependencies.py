from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_access
from app.db.session import get_session
from app.models.user import User, UserSession
from app.services.accounts import valid

# 在响应发出前完成事务，避免客户端先收到成功，提交随后失败。
DB = Annotated[AsyncSession, Depends(get_session, scope="function")]


def trusted(request: Request) -> None:
    """Cookie 会被自动附带，写操作必须来自配置中的前端或同源 Swagger。"""
    origin = request.headers.get("origin")
    if not origin or origin not in [
        *settings.cors_origins,
        str(request.base_url).rstrip("/"),
    ]:
        raise HTTPException(403, "请求来源不受信任")


async def current_user(
    db: DB,
    request: Request,
    auth: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
) -> User:
    try:
        uid, sid = decode_access(auth.credentials)
    except (InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(401, "登录凭证无效或已过期") from None
    # 逐次检查会话和账号。即使 JWT 尚未到期，撤销后也不能继续访问。
    user = await db.get(User, uid)
    record = await db.get(UserSession, sid)
    if (
        not user
        or not user.is_active
        or not record
        or record.user_id != uid
        or not valid(record)
    ):
        raise HTTPException(401, "登录已失效，请重新登录")
    request.state.sid = sid
    return user


Me = Annotated[User, Depends(current_user)]


def require_admin(user: Me) -> User:
    if user.role != "admin":
        raise HTTPException(403, "权限不足")
    return user


Admin = Annotated[User, Depends(require_admin)]
