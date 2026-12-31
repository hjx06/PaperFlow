from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from sqlalchemy import select

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.db.session import sessions
from app.models.comparison import Run
from app.models.library import Folder, Paper
from app.models.retrieval import Job
from app.models.review import Review
from app.rag.evidence import Evidence
from app.rag.jobs import strategy
from app.repositories import comparison as repo
from app.schemas.comparison import Confirm, Pick, Plan, Title
from app.schemas.system import Result
from app.services.assistant import AssistantResponse
from app.services.comparison import SYSTEM

router = APIRouter(prefix="/comparisons", tags=["文献对比"])


@router.get("/catalog")
async def catalog(request: Request, db: DB, user: Me) -> Result[list]:
    uid = user.id
    papers = list(
        await db.scalars(
            select(Paper)
            .where(Paper.user_id == uid, Paper.deleted_at.is_(None))
            .order_by(Paper.updated_at.desc())
        )
    )
    # 重建失败不会替换可读版本。选择器与详情使用相同的有效索引条件。
    latest = {}
    jobs = {}
    hashes = {p.id: p.sha256 for p in papers}
    for j in await db.scalars(
        select(Job).where(Job.user_id == uid, Job.paper_id.in_(hashes)).order_by(Job.id)
    ):
        latest[j.paper_id] = j.status
        if j.active and j.strategy == strategy() and j.sha == hashes[j.paper_id]:
            jobs[j.paper_id] = j
        elif j.active:
            latest[j.paper_id] = "stale"
    versions: dict[int, list[int]] = {}
    for pid, key, v in await db.execute(
        select(Review.paper_id, Review.id, Review.version)
        .where(Review.user_id == uid, Review.state == "completed")
        .order_by(Review.id.desc())
    ):
        if pid in jobs and jobs[pid].active and jobs[pid].id == v:
            versions.setdefault(pid, []).append(key)
    folders = {
        f.id: f.name
        for f in await db.scalars(select(Folder).where(Folder.user_id == uid))
    }
    return ok(
        request,
        [
            {
                "id": p.id,
                "title": p.title,
                "authors": p.authors,
                "year": p.year,
                "folder": folders.get(p.folder_id),
                "status": jobs[p.id].status
                if p.id in jobs
                else latest.get(p.id, "none"),
                "version": jobs[p.id].id
                if p.id in jobs and jobs[p.id].active
                else None,
                "reviews": versions.get(p.id, []),
            }
            for p in papers
        ],
    )


@router.get("")
async def history(
    request: Request, db: DB, user: Me, page: int = Query(1, ge=1, le=100000)
) -> Result[dict]:
    rows = list(
        await db.scalars(
            select(Run)
            .where(Run.user_id == user.id)
            .order_by(Run.updated_at.desc(), Run.id.desc())
            .offset((page - 1) * 12)
            .limit(13)
        )
    )
    return ok(
        request, {"items": [repo.summary(r) for r in rows[:12]], "more": len(rows) > 12}
    )


@router.post("")
async def create(request: Request, db: DB, user: Me, data: Plan) -> Result[int]:
    uid = user.id
    await db.commit()
    return ok(request, await repo.create(uid, data))


@router.get("/{key}")
async def detail(request: Request, db: DB, user: Me, key: int) -> Result[dict]:
    return ok(request, await repo.detail(db, user.id, key))


@router.patch("/{key}")
async def rename(
    request: Request, db: DB, user: Me, key: int, data: Title
) -> Result[None]:
    r, _ = await repo.load(db, user.id, key, True)
    r.title = data.title
    return ok(request, None)


@router.delete("/{key}")
async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    r, _ = await repo.load(db, user.id, key, True)
    if r.state == "running":
        raise HTTPException(409, "请先停止生成")
    await db.delete(r)
    return ok(request, None)


@router.post("/{key}/refresh")
async def refresh(request: Request, db: DB, user: Me, key: int) -> Result[int]:
    r, ms = await repo.load(db, user.id, key)
    if len(ms) != r.size:
        raise repo.expired()
    plan = Plan(
        members=[Pick(paper_id=m.paper_id, review_id=m.review_id) for m in ms],
        dimensions=r.dimensions,
        question=r.question,
    )
    return await create(request, db, user, plan)


@router.get("/{key}/citations/{code}")
async def cite(
    request: Request,
    db: DB,
    user: Me,
    key: int,
    code: str = Path(pattern=r"^[A-D][1-9]\d?$"),
) -> Result[Evidence]:
    return ok(request, await repo.citation(db, user.id, key, code))


@router.post("/{key}/prepare")
async def prepare(request: Request, db: DB, user: Me, key: int) -> Result[dict]:
    return ok(request, await repo.prepare(db, user.id, key))


@router.delete("/{key}/prepare")
async def cancel(
    request: Request, db: DB, user: Me, key: int, body: dict
) -> Result[None]:
    r, _ = await repo.load(db, user.id, key, True)
    if body.get("ticket") == r.ticket:
        r.ticket = r.expires = r.offer = None
    return ok(request, None)


@router.post(
    "/{key}/stream",
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def generate(
    request: Request, db: DB, user: Me, key: int, body: Confirm
) -> Response:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        call, prompt, dims = await repo.claim(
            tx, uid, key, body, request.state.request_id
        )
    return AssistantResponse(
        request, (SYSTEM, prompt), call, comparison=(key, body.keys, dims)
    )
