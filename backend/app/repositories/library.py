from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.library import Folder, Paper, PaperTag, Tag
from app.models.user import User
from app.schemas.library import Group, Listing, Overview, QueryParams, Record

GroupType = TypeVar("GroupType", Folder, Tag)


def missing() -> HTTPException:
    return HTTPException(404, "文献或分组不存在")


async def lock_owner(db: AsyncSession, uid: int) -> None:
    """同一账号的短写事务串行化，解析文件不持有该锁。锁定读取可看到并发提交的新数据。"""
    if not await db.scalar(
        select(User.id)
        .where(User.id == uid, User.is_active.is_(True))
        .with_for_update()
    ):
        raise HTTPException(401, "账号已失效")


async def group(
    db: AsyncSession, uid: int, model: type[GroupType], key: int, *, lock: bool = False
) -> GroupType:
    stmt = select(model).where(model.user_id == uid, model.id == key)
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise missing()
    return row


async def owned(db: AsyncSession, uid: int, key: int, *, lock: bool = False) -> Paper:
    stmt = select(Paper).where(Paper.user_id == uid, Paper.id == key)
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise missing()
    return row


async def records(
    db: AsyncSession, uid: int, rows: list[Paper], *, lock: bool = False
) -> list[Record]:
    """先分页取主表，随后只查本页的关联，避免多标签造成重复计数或逐行查询。"""
    result = {row.id: Record.model_validate(row) for row in rows}
    if result:
        stmt = (
            select(PaperTag.paper_id, Tag)
            .join(Tag, Tag.id == PaperTag.tag_id)
            .where(
                PaperTag.user_id == uid,
                Tag.user_id == uid,
                PaperTag.paper_id.in_(result.keys()),
            )
            .order_by(Tag.name)
        )
        for key, tag in await db.execute(stmt.with_for_update() if lock else stmt):
            result[key].tags.append(Group.model_validate(tag))
    return list(result.values())


async def listing(db: AsyncSession, uid: int, params: QueryParams) -> Listing:
    p = params
    query = select(Paper).where(
        Paper.user_id == uid,
        Paper.deleted_at.is_not(None) if p.trash else Paper.deleted_at.is_(None),
    )
    if p.stage:
        from app.repositories.desk import stages

        index = stages(uid)
        query = query.where(
            Paper.id.in_(select(index.c.paper).where(index.c.stage == p.stage))
        )
    if p.indexed is not None:
        from app.models.retrieval import Job

        indexed = Paper.id.in_(
            select(Job.paper_id).where(Job.user_id == uid, Job.active)
        )
        query = query.where(indexed if p.indexed else ~indexed)
    if p.q:
        query = query.where(
            or_(
                *(
                    col.contains(p.q, autoescape=True)
                    for col in (Paper.title, Paper.authors, Paper.doi, Paper.filename)
                )
            )
        )
    if p.folder is not None:
        if p.folder:
            await group(db, uid, Folder, p.folder)
        query = query.where(Paper.folder_id == (p.folder or None))
    if p.tag:
        await group(db, uid, Tag, p.tag)
        query = query.where(
            Paper.id.in_(
                select(PaperTag.paper_id).where(
                    PaperTag.user_id == uid, PaperTag.tag_id == p.tag
                )
            )
        )
    if p.favorite:
        query = query.where(Paper.favorite.is_(True))
    if p.year:
        query = query.where(Paper.year == p.year)
    count = await db.scalar(select(func.count()).select_from(query.subquery()))
    order = {
        "title": Paper.title.asc(),
        "year": Paper.year.desc(),
        "created": Paper.created_at.desc(),
        "updated": Paper.updated_at.desc(),
        "deleted": Paper.deleted_at.desc(),
    }[p.sort]
    rows = await db.scalars(
        query.order_by(order, Paper.id.desc())
        .limit(p.size)
        .offset((p.page - 1) * p.size)
    )
    return Listing(total=count or 0, items=await records(db, uid, list(rows)))


async def overview(db: AsyncSession, uid: int) -> Overview:
    total, stars, free = (
        await db.execute(
            select(
                func.count(Paper.id),
                func.count(case((Paper.favorite.is_(True), 1))),
                func.count(case((Paper.folder_id.is_(None), 1))),
            ).where(Paper.user_id == uid, Paper.deleted_at.is_(None))
        )
    ).one()
    recent = await db.scalars(
        select(Paper)
        .where(Paper.user_id == uid, Paper.deleted_at.is_(None))
        .order_by(Paper.id.desc())
        .limit(5)
    )
    return Overview(
        total=total,
        favorites=stars,
        unfiled=free,
        recent=await records(db, uid, list(recent)),
        max_file_mb=settings.max_file_mb,
    )
