from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Subquery

from app.core.config import ROOT, settings
from app.models.chat import Chat
from app.models.comparison import Member, Run
from app.models.library import Paper
from app.models.retrieval import Job
from app.models.review import Review
from app.models.writing import Draft, Note, Version
from app.rag import jobs, vectors

RECENT_LIMIT = 8


def stages(uid: int | None) -> Subquery:
    # 只取最近任务，旧版可用的重建失败独立计数。
    latest = select(
        Job.paper_id,
        func.max(Job.id).label("last"),
        func.max(Job.active).label("active"),
    ).group_by(Job.paper_id)
    if uid is not None:
        latest = latest.where(Job.user_id == uid)
    t = latest.subquery()
    state = case(
        (Job.status.in_(jobs.RUNNING), "busy"),
        (
            Job.status.in_(["failed", "cancelled"]),
            case((t.c.active == 1, "retry"), else_="failed"),
        ),
        (
            Job.active
            & (
                (Job.strategy != jobs.strategy())
                | (Job.model != vectors.spec())
                | (Job.dimension != 1024)
            ),
            "failed",
        ),
        (
            Job.status == "ready",
            "ready"
            if vectors.available()
            and (ROOT / settings.vector_dir / "chroma.sqlite3").is_file()
            else "keyword",
        ),
        (Job.status == "keyword", "keyword"),
        else_="none",
    )
    stmt = (
        select(Paper.id.label("paper"), state.label("stage"))
        .outerjoin(t, t.c.paper_id == Paper.id)
        .outerjoin(Job, Job.id == t.c.last)
        .where(Paper.deleted_at.is_(None))
    )
    if uid is not None:
        stmt = stmt.where(Paper.user_id == uid)
    return stmt.subquery()


async def counts(db: AsyncSession, uid: int | None) -> dict:
    t = stages(uid)
    return dict(
        (await db.execute(select(t.c.stage, func.count()).group_by(t.c.stage))).all()
    )


def draft_hint():
    """只提取当前保存版本的短问题，不把候选、笔记或正文读入列表。"""
    return (
        select(
            func.left(
                func.json_unquote(func.json_extract(Version.content, "$.question")), 42
            )
        )
        .where(Version.draft_id == Draft.id, Version.revision == Draft.revision)
        .correlate(Draft)
        .scalar_subquery()
        .label("question")
    )


async def overview(db: AsyncSession, uid: int) -> dict:
    recent = []
    totals = {}
    for model, name, path in [
        (Chat, "问答", "/chat?session="),
        (Run, "对比", "/comparison/"),
        (Draft, "综述", "/reviews?id="),
        (Note, "笔记", "/notes?id="),
    ]:
        stmt = select(model.id, model.title, model.updated_at).where(
            model.user_id == uid
        )
        if model is Note:
            stmt = stmt.where(Note.deleted.is_(False))
        if model is Run:
            members = (
                select(func.count())
                .select_from(Member)
                .join(Paper, Paper.id == Member.paper_id)
                .where(
                    Member.run_id == Run.id,
                    Member.user_id == uid,
                    Paper.deleted_at.is_(None),
                )
                .correlate(Run)
                .scalar_subquery()
            )
            stmt = stmt.where(members == Run.size)
        totals[name] = await db.scalar(
            select(func.count()).select_from(stmt.subquery())
        )
        if model is Draft:
            stmt = stmt.add_columns(draft_hint(), Draft.revision)
        for key, title, dt, *extra in await db.execute(
            stmt.order_by(model.updated_at.desc(), model.id.desc()).limit(RECENT_LIMIT)
        ):
            recent.append(
                {
                    "kind": name,
                    "title": title,
                    "url": path + str(key),
                    "time": dt,
                    **(
                        {"question": extra[0], "revision": extra[1], "id": key}
                        if extra
                        else {}
                    ),
                }
            )
    for key, pid, title, dt in await db.execute(
        select(Review.id, Paper.id, Paper.title, Review.updated_at)
        .join(Paper, Review.paper_id == Paper.id)
        .join(Job, Review.version == Job.id)
        .where(
            Review.user_id == uid,
            Paper.user_id == uid,
            Paper.deleted_at.is_(None),
            Job.active,
            Review.report.is_not(None),
            Review.state == "completed",
        )
        .order_by(Review.updated_at.desc(), Review.id.desc())
        .limit(RECENT_LIMIT)
    ):
        recent.append(
            {
                "kind": "精读",
                "title": title,
                "url": f"/review/{pid}?v={key}",
                "map": f"/mindmap/{pid}?v={key}",
                "time": dt,
            }
        )
    return {
        "index": await counts(db, uid),
        "totals": totals,
        "recent": sorted(recent, key=lambda r: r["time"], reverse=True)[:RECENT_LIMIT],
    }
