from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import case, func, select

from app.api.dependencies import DB, Admin
from app.api.v1.auth import ok
from app.core.time import utc_now
from app.models.ai import Event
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
    event = Event(
        request_id=request.state.request_id,
        actor=admin.id,
        target=id,
        action="enable" if data.is_active else "disable",
        result="success",
        created_at=utc_now(),
    )
    try:
        target = await set_status(db, admin, id, data.is_active)
    except HTTPException as exc:
        event.result = "denied"
        event.error = str(exc.status_code)
        db.add(event)
        await db.commit()
        raise
    db.add(event)
    return ok(request, Person.model_validate(target))


@router.get("/events")
async def events(
    request: Request,
    db: DB,
    admin: Admin,
    start: date | None = None,
    end: date | None = None,
    action: Literal["enable", "disable"] | None = None,
    result: Literal["success", "denied"] | None = None,
    page: int = Query(1, ge=1, le=100000),
) -> Result[dict]:
    stmt = select(Event)
    if start and end and start > end or end and end.year == 9999:
        raise HTTPException(422, "请检查操作日期范围")
    if start:
        stmt = stmt.where(Event.created_at >= start)
    if end:
        stmt = stmt.where(Event.created_at < end + timedelta(days=1))
    if action:
        stmt = stmt.where(Event.action == action)
    if result:
        stmt = stmt.where(Event.result == result)
    rows = await db.scalars(
        stmt.order_by(Event.created_at.desc(), Event.request_id)
        .offset((page - 1) * 20)
        .limit(21)
    )
    data = [
        {
            k: getattr(r, k)
            for k in (
                "request_id",
                "actor",
                "target",
                "created_at",
                "result",
                "action",
                "error",
            )
        }
        for r in rows
    ]
    return ok(request, {"rows": data[:20], "more": len(data) > 20})


@router.get("/system")
async def system(request: Request, db: DB, admin: Admin) -> Result[dict]:
    from app.ai.deepseek import configured
    from app.models.ai import Call
    from app.rag import vectors
    from app.repositories.desk import counts

    last = await db.scalar(
        select(Call)
        .where(Call.status != "running")
        .order_by(Call.ended_at.desc(), Call.started_at.desc())
        .limit(1)
    )
    return ok(
        request,
        {
            "database": True,
            "files": vectors.available(),
            "loaded": vectors.loaded,
            "configured": configured(),
            "last": last.status if last else None,
            "index": await counts(db, None),
        },
    )
