from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.models.library import Folder, Paper, PaperTag, Tag
from app.repositories.library import group, lock_owner, missing, owned, records
from app.schemas.library import Batch, Edit, Favorite, Group, Record


async def name_group(
    db: AsyncSession,
    uid: int,
    model: type[Folder] | type[Tag],
    name: str,
    key: int | None = None,
) -> Group:
    await lock_owner(db, uid)
    row = (
        await group(db, uid, model, key, lock=True)
        if key is not None
        else model(user_id=uid)
    )
    row.name = name
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        if exc.orig.args[0] == 1062:
            raise HTTPException(409, "该名称已存在") from None
        raise
    return Group.model_validate(row)


async def remove_group(
    db: AsyncSession, uid: int, model: type[Folder] | type[Tag], key: int
) -> None:
    await lock_owner(db, uid)
    row = await group(db, uid, model, key, lock=True)
    if model is Folder:
        # 包含回收站。复合外键不能整体 SET NULL，否则会清空 user_id。
        await db.execute(
            update(Paper)
            .where(Paper.user_id == uid, Paper.folder_id == key)
            .values(folder_id=None)
        )
    else:
        affected = select(PaperTag.paper_id).where(
            PaperTag.user_id == uid, PaperTag.tag_id == key
        )
        await db.execute(
            update(Paper)
            .where(Paper.user_id == uid, Paper.id.in_(affected))
            .values(updated_at=utc_now())
        )
    await db.delete(row)


async def edit(db: AsyncSession, uid: int, key: int, data: Edit | Favorite) -> Record:
    await lock_owner(db, uid)
    row = await owned(db, uid, key, lock=True)
    if row.deleted_at:
        raise HTTPException(409, "请先恢复这篇文献")
    fields = data.model_dump(exclude_unset=True)
    if fields.get("folder_id"):
        await group(db, uid, Folder, fields["folder_id"], lock=True)
    if "tag_ids" in fields:
        ids = set(fields.pop("tag_ids"))
        valid = set(
            await db.scalars(
                select(Tag.id)
                .where(Tag.user_id == uid, Tag.id.in_(ids))
                .with_for_update()
            )
        )
        if ids != valid:
            raise missing()
        await db.execute(
            delete(PaperTag).where(PaperTag.user_id == uid, PaperTag.paper_id == key)
        )
        db.add_all([PaperTag(user_id=uid, paper_id=key, tag_id=i) for i in ids])
    for field, value in fields.items():
        setattr(row, field, None if value == "" else value)
    row.updated_at = utc_now()
    await db.flush()
    # 同一秒内再次编辑可能触发数据库 onupdate，显式加载失效字段。
    await db.refresh(row, attribute_names=["updated_at"])
    return (await records(db, uid, [row], lock=True))[0]


async def batch(db: AsyncSession, uid: int, data: Batch) -> int:
    """先核对整批和目标，再执行变更。任何一条不属于本人都不会部分提交。"""
    await lock_owner(db, uid)
    ids = set(data.ids)
    rows = list(
        await db.scalars(
            select(Paper)
            .where(Paper.user_id == uid, Paper.id.in_(ids))
            .with_for_update()
        )
    )
    if len(rows) != len(ids):
        raise missing()
    if data.action in ("move", "tag") and any(r.deleted_at for r in rows):
        raise HTTPException(409, "请先恢复回收站内的文献")
    if data.action == "move" and data.folder_id:
        await group(db, uid, Folder, data.folder_id, lock=True)
    linked: set[int] = set()
    if data.tag_id:
        await group(db, uid, Tag, data.tag_id, lock=True)
        links = list(
            await db.execute(
                select(PaperTag.paper_id, PaperTag.tag_id)
                .where(PaperTag.user_id == uid, PaperTag.paper_id.in_(ids))
                .with_for_update()
            )
        )
        from collections import Counter

        counts = Counter(key for key, _ in links)
        linked = {key for key, tag in links if tag == data.tag_id}
        if any(counts[key] >= 100 for key in ids - linked):
            raise HTTPException(409, "每篇文献最多关联 100 个标签")
    now = utc_now()
    if data.action == "trash":
        from app.rag.jobs import invalidate

        await invalidate(db, uid, ids)
    if data.action == "restore":
        import asyncio

        from app.rag.jobs import check_file, invalidate
        from app.services.pdf_store import paper_path

        for p in rows:
            path = paper_path(uid, p.storage_key)
            if not path.is_file() or not await asyncio.to_thread(
                check_file, path, p.sha256
            ):
                await invalidate(db, uid, {p.id}, True)
    for row in rows:
        match data.action:
            case "move":
                row.folder_id = data.folder_id
            case "tag":
                if row.id not in linked:
                    db.add(PaperTag(user_id=uid, paper_id=row.id, tag_id=data.tag_id))
                    row.updated_at = now
            case "trash":
                row.deleted_at = row.deleted_at or now
            case "restore":
                row.deleted_at = None
    await db.flush()
    return len(ids)
