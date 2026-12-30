from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import case, func, select

from app.api.dependencies import DB, Admin
from app.api.v1.auth import ok
from app.core.time import utc_now
from app.models.user import User
from app.repositories.users import search
from app.schemas.accounts import Page, Person, Statistics, Status
from app.schemas.system import Result
from app.services.accounts import set_status

router = APIRouter(prefix="/admin", tags=["用户管理"])


@router.get("/statistics", summary="统计账号状态和近七天注册量")
async def statistics(request: Request, db: DB, admin: Admin) -> Result[Statistics]:
    week = utc_now() - timedelta(days=7)
    total, active, recent = (
        await db.execute(
            select(
                func.count(User.id),
                func.count(case((User.is_active.is_(True), 1))),
                func.count(case((User.created_at >= week, 1))),
            )
        )
    ).one()
    return ok(
        request,
        Statistics(
            total=total,
            active=int(active or 0),
            disabled=total - int(active or 0),
            recent=int(recent or 0),
        ),
    )


@router.get("/users", summary="分页查询用户名或邮箱，按角色和状态筛选")
async def users(
    request: Request,
    db: DB,
    admin: Admin,
    q: str = Query("", max_length=254, description="用户名或邮箱片段"),
    role: Literal["admin", "user"] | None = None,
    active: bool | None = None,
    page: int = Query(1, ge=1, le=1000000),
    size: int = Query(10, ge=1, le=50),
) -> Result[Page]:
    total, rows = await search(db, q, role, active, page, size)
    return ok(
        request, Page(total=total, items=[Person.model_validate(row) for row in rows])
    )


@router.get("/users/{id}", summary="查看指定用户详情")
async def detail(request: Request, db: DB, admin: Admin, id: int) -> Result[Person]:
    row = await db.get(User, id)
    if not row:
        raise HTTPException(404, "用户不存在")
    return ok(request, Person.model_validate(row))


@router.patch("/users/{id}/status", summary="启用或禁用指定账号，禁用时撤销全部会话")
async def status(
    request: Request, db: DB, admin: Admin, id: int, data: Status
) -> Result[Person]:
    target = await set_status(db, admin, id, data.is_active)
    return ok(request, Person.model_validate(target))
