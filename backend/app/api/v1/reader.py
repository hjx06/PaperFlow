from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.models.reader import Annotation, Reading
from app.repositories import reader as repo
from app.schemas.reader import CreateMark, Mark, Progress, Recent, Resume, UpdateMark
from app.schemas.system import Result
from app.services.pdf_store import original

router = APIRouter(tags=["文献阅读"])


@router.get("/reading/recent", summary="最近阅读，排除回收站")
async def recent(
    request: Request,
    db: DB,
    user: Me,
    page: int = Query(1, ge=1, le=1000000),
    size: int = Query(5, ge=1, le=50),
) -> Result[list[Recent]]:
    return ok(request, await repo.recent(db, user.id, (page - 1) * size, size))


@router.get(
    "/papers/{key}/content", summary="载入本人在库 PDF", response_class=FileResponse
)
async def content(db: DB, user: Me, key: int) -> FileResponse:
    return original(await repo.readable(db, user.id, key))


@router.get("/papers/{key}/progress", summary="获取已保存的阅读位置")
async def progress(
    request: Request, db: DB, user: Me, key: int
) -> Result[Resume | None]:
    await repo.readable(db, user.id, key)
    row = await db.get(Reading, (user.id, key))
    return ok(request, Resume.model_validate(row) if row else None)


@router.put("/papers/{key}/progress", summary="更新阅读位置和缩放偏好")
async def save(
    request: Request, db: DB, user: Me, key: int, data: Progress
) -> Result[Resume]:
    await repo.readable(db, user.id, key, write=True, page=data.page)
    row = await db.get(Reading, (user.id, key), with_for_update=True)
    if row is None:
        row = Reading(user_id=user.id, paper_id=key)
        db.add(row)
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    row.last_read = datetime.now(UTC).replace(tzinfo=None)
    await db.flush()
    return ok(request, Resume.model_validate(row))


@router.get("/papers/{key}/annotations", summary="按页列出摘录与批注")
async def annotations(
    request: Request, db: DB, user: Me, key: int
) -> Result[list[Mark]]:
    await repo.readable(db, user.id, key)
    rows = await db.scalars(
        select(Annotation)
        .where(Annotation.user_id == user.id, Annotation.paper_id == key)
        .order_by(Annotation.page, Annotation.id)
    )
    return ok(request, [Mark.model_validate(r) for r in rows])


@router.post(
    "/papers/{key}/annotations",
    status_code=201,
    summary="保存 PDF 用户空间的高亮和批注",
)
async def create(
    request: Request, db: DB, user: Me, key: int, data: CreateMark
) -> Result[Mark]:
    await repo.readable(db, user.id, key, write=True, page=data.page)
    row = Annotation(user_id=user.id, paper_id=key, **data.model_dump())
    db.add(row)
    await db.flush()
    await db.refresh(row)
    return ok(request, Mark.model_validate(row))


@router.patch("/papers/{key}/annotations/{mid}", summary="修改颜色或批注正文")
async def edit(
    request: Request, db: DB, user: Me, key: int, mid: int, data: UpdateMark
) -> Result[Mark]:
    row = await repo.mark(db, user.id, key, mid)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await db.flush()
    await db.refresh(row)
    return ok(request, Mark.model_validate(row))


@router.delete("/papers/{key}/annotations/{mid}", summary="移除本人标记")
async def remove(
    request: Request, db: DB, user: Me, key: int, mid: int
) -> Result[None]:
    await db.delete(await repo.mark(db, user.id, key, mid))
    return ok(request, None)
