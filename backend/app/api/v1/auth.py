from typing import TypeVar

from fastapi import APIRouter, Depends, Request, Response
from jwt import InvalidTokenError

from app.api.dependencies import DB, Me, trusted
from app.core.security import decode_access
from app.core.time import utc_now
from app.models.user import UserSession
from app.schemas.accounts import Identity, Login, Person, Registration, Ticket
from app.schemas.system import Result
from app.services import accounts as service

T = TypeVar("T")
router = APIRouter(prefix="/auth", tags=["账号认证"])
origin = [Depends(trusted)]


def ok(request: Request, data: T) -> Result[T]:
    return Result(data=data, request_id=request.state.request_id)


@router.post(
    "/register", summary="注册普通用户和默认偏好", status_code=201, dependencies=origin
)
async def register(request: Request, db: DB, data: Registration) -> Result[Person]:
    return ok(request, Person.model_validate(await service.register(db, data)))


@router.post("/login", summary="使用用户名或邮箱登录", dependencies=origin)
async def login(
    request: Request, response: Response, db: DB, data: Login
) -> Result[Ticket]:
    service.limit(request.client.host if request.client else "local")
    return ok(request, await service.login(db, data, response))


@router.post(
    "/refresh", summary="轮换刷新凭证，无 Cookie 时返回空值", dependencies=origin
)
async def refresh(
    request: Request, response: Response, db: DB
) -> Result[Ticket | None]:
    raw = request.cookies.get(service.COOKIE)
    return ok(request, await service.refresh(db, raw, response) if raw else None)


@router.post("/logout", summary="撤销当前会话并清除刷新凭证", dependencies=origin)
async def logout(request: Request, response: Response, db: DB) -> Result[None]:
    raw = request.cookies.get(service.COOKIE)
    if raw:
        row = await service.by_cookie(db, raw)
        if row:
            row.revoked_at = utc_now()
    # Cookie 被手动清除时，也要撤销客户端仍持有的有效访问令牌对应会话。
    bearer = request.headers.get("Authorization", "")
    if bearer.startswith("Bearer "):
        try:
            uid, sid = decode_access(bearer[7:])
        except (InvalidTokenError, KeyError, ValueError, TypeError):
            pass
        else:
            record = await db.get(UserSession, sid, with_for_update=True)
            if record and record.user_id == uid:
                record.revoked_at = utc_now()
    response.delete_cookie(service.COOKIE, path=service.PATH)
    return ok(request, None)


@router.get("/me", summary="查询当前账号及偏好")
async def me(request: Request, db: DB, user: Me) -> Result[Identity]:
    return ok(request, await service.identity(db, user))
