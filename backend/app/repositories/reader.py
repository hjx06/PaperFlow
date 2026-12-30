from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import Paper
from app.models.reader import Annotation, Reading
from app.repositories.library import lock_owner, owned
from app.schemas.reader import Recent, Resume


def missing() -> HTTPException:
    return HTTPException(404, "文献或标记不存在，文献可能已移入回收站")


async def readable(
    db: AsyncSession,
    uid: int,
    key: int,
    *,
    write: bool = False,
    page: int | None = None,
) -> Paper:
    # 与回收操作使用相同的锁顺序，删除后不能继续提交进度或标记。
    if write:
        await lock_owner(db, uid)
    paper = await owned(db, uid, key, lock=write)
    if paper.deleted_at:
        raise missing()
    if page is not None and page > paper.pages:
        raise HTTPException(422, "页码超出文献范围")
    return paper


async def mark(db: AsyncSession, uid: int, key: int, mid: int) -> Annotation:
    await readable(db, uid, key, write=True)
    row = await db.scalar(
        select(Annotation)
        .where(
            Annotation.user_id == uid, Annotation.paper_id == key, Annotation.id == mid
        )
        .with_for_update()
    )
    if not row:
        raise missing()
    return row


async def recent(db: AsyncSession, uid: int, offset: int, size: int) -> list[Recent]:
    rows = await db.execute(
        select(Reading, Paper.title, Paper.pages)
        .join(Paper, Paper.id == Reading.paper_id)
        .where(Reading.user_id == uid, Paper.user_id == uid, Paper.deleted_at.is_(None))
        .order_by(Reading.last_read.desc(), Reading.paper_id.desc())
        .offset(offset)
        .limit(size)
    )
    return [
        Recent(**Resume.model_validate(r).model_dump(), title=t, pages=n)
        for r, t, n in rows
    ]
