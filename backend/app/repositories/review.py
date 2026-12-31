from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.deepseek import ModelError, configured
from app.core.config import settings
from app.db.session import sessions
from app.models.library import Paper
from app.models.review import Review
from app.rag.evidence import Evidence, Scope
from app.rag.search import allowed, locate
from app.repositories.ai import now
from app.repositories.reader import readable
from app.schemas.review import Choice
from app.services.dialog import digest, valid
from app.services.review import collect, initial


def stale() -> HTTPException:
    return HTTPException(409, "预览或来源已失效，请重新准备")


async def owned(
    db: AsyncSession, uid: int, key: int, write: bool = False
) -> tuple[Review, Paper]:
    stmt = select(Review).where(Review.user_id == uid, Review.id == key)
    pid = await db.scalar(stmt.with_only_columns(Review.paper_id))
    if not pid:
        raise HTTPException(404, "版本不存在")
    p = await readable(db, uid, pid, write=write)
    row = await db.scalar(stmt.with_for_update() if write else stmt)
    if not row:
        raise HTTPException(404, "版本不存在")
    return row, p


async def active(db: AsyncSession, r: Review) -> bool:
    rows, _ = await allowed(db, r.user_id, Scope(ids=[r.paper_id]))
    return bool(
        rows
        and rows[0][0].id == r.version
        and rows[0][1].title == r.coverage.get("title", rows[0][1].title)
    )


async def source(db: AsyncSession, r: Review, n: int) -> Evidence:
    if not 1 <= n <= len(r.sources):
        raise HTTPException(404, "引用不存在")
    ref = r.sources[n - 1]
    e = await locate(db, r.user_id, r.paper_id, ref["chunk_id"])
    if e.version != r.version or not valid(e) or digest(e) != ref["digest"]:
        raise stale()
    e.citation = n
    return e


async def prepare(uid: int, pid: int) -> dict:
    items, refs, coverage = await collect(uid, pid)
    async with sessions.begin() as db:
        await readable(db, uid, pid, write=True)
        await db.execute(
            delete(Review).where(Review.state == "prepared", Review.expires < now())
        )
        r = Review(
            user_id=uid,
            paper_id=pid,
            version=items[0].version,
            state="prepared",
            ticket=uuid4().hex,
            expires=now() + timedelta(minutes=10),
            model=settings.llm_model,
            sources=refs,
            coverage=coverage,
        )
        if not await active(db, r):
            raise stale()
        db.add(r)
        await db.flush()
        return {
            "id": r.id,
            "ticket": r.ticket,
            "items": items,
            "refs": refs,
            "coverage": coverage,
            "configured": configured(),
            "model": r.model,
        }


async def claim(
    db: AsyncSession, uid: int, pid: int, choice: Choice
) -> tuple[Review, list[Evidence], Paper]:
    p = await readable(db, uid, pid, write=True)
    r = await db.scalar(
        select(Review)
        .where(
            Review.user_id == uid,
            Review.paper_id == pid,
            Review.ticket == choice.ticket,
        )
        .with_for_update()
    )
    if (
        not r
        or r.state != "prepared"
        or not r.expires
        or r.expires <= now()
        or r.model != settings.llm_model
        or not await active(db, r)
    ):
        raise stale()
    chosen = [(i, s) for i, s in enumerate(r.sources, 1) if s["chunk_id"] in choice.ids]
    if [s["chunk_id"] for _, s in chosen] != choice.ids or sum(
        s["cost"] for _, s in chosen
    ) > min(settings.review_budget, r.coverage["budget"]):
        raise stale()
    items = []
    for i, _ in chosen:
        e = await source(db, r, i)
        if e.page > p.pages:
            raise stale()
        e.citation = len(items) + 1
        items.append(e)
    r.sources = [s for _, s in chosen]
    r.ticket = None
    r.expires = None
    return r, items, p


async def publish(key: int, uid: int, report: dict) -> None:
    try:
        async with sessions.begin() as db:
            r, p = await owned(db, uid, key, True)
            if r.state != "running" or not await active(db, r):
                raise stale()
            for n in range(1, len(r.sources) + 1):
                await source(db, r, n)
            r.report = report
            r.tree = initial(p.title, report, r.sources)
            r.state = "completed"
    except HTTPException:
        raise ModelError("stale", "文献或索引变化，未保存报告，请重新准备") from None
