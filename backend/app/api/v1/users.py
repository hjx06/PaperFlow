from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.repositories.users import preferences
from app.schemas.accounts import ChangePassword, Options, Person, Preferences, Profile
from app.schemas.system import Result
from app.services import accounts, avatars

router = APIRouter(prefix="/users/me", tags=["个人中心"])


@router.get("", summary="查看个人资料")
async def profile(request: Request, user: Me) -> Result[Person]:
    return ok(request, Person.model_validate(user))


@router.patch("", summary="修改昵称和个人简介")
async def update(request: Request, db: DB, user: Me, data: Profile) -> Result[Person]:
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(user, key, (value or "").strip() or None)
    await db.flush()
    return ok(request, Person.model_validate(user))


@router.put("/password", summary="验证当前密码并修改密码，撤销全部会话")
async def password(
    request: Request, response: Response, db: DB, user: Me, data: ChangePassword
) -> Result[None]:
    await accounts.change_password(db, user, data)
    response.delete_cookie(accounts.COOKIE, path=accounts.PATH)
    return ok(request, None)


@router.get("/settings", summary="读取主题及导航偏好")
async def options(request: Request, db: DB, user: Me) -> Result[Options]:
    return ok(request, Options.model_validate(await preferences(db, user.id)))


@router.patch("/settings", summary="保存主题及导航偏好")
async def save_options(
    request: Request, db: DB, user: Me, data: Preferences
) -> Result[Options]:
    row = await preferences(db, user.id)
    for key, value in data.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    await db.flush()
    return ok(request, Options.model_validate(row))


@router.post("/avatar", summary="上传并裁剪个人头像，最大 3 MB")
async def upload(
    request: Request, db: DB, user: Me, file: UploadFile
) -> Result[Person]:
    await avatars.replace(db, user, await file.read(avatars.LIMIT + 1))
    return ok(request, Person.model_validate(user))


@router.delete("/avatar", summary="恢复默认头像")
async def delete(request: Request, db: DB, user: Me) -> Result[Person]:
    await avatars.replace(db, user, None)
    return ok(request, Person.model_validate(user))


@router.get(
    "/avatar/{name}",
    summary="读取本人头像，管理员可查看用户头像",
    response_class=FileResponse,
)
async def avatar(name: str, user: Me, db: DB) -> FileResponse:
    from sqlalchemy import select

    from app.models.user import User

    if user.avatar != name and (
        user.role != "admin"
        or not await db.scalar(select(User.id).where(User.avatar == name))
    ):
        raise HTTPException(404, "头像不存在")
    file = avatars.path(name)
    if not file.is_file():
        raise HTTPException(404, "头像不存在")
    return FileResponse(
        file, media_type="image/webp", headers={"Cache-Control": "private, no-store"}
    )
