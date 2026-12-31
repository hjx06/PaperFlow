from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.core.config import ROOT, settings
from app.models.library import Paper
from app.models.retrieval import Job
from app.rag import jobs, vectors
from app.rag.evidence import Batch, Evidence, Progress, Results, Search
from app.rag.search import locate, retrieve
from app.repositories.reader import readable
from app.schemas.system import Result

router = APIRouter(tags=["本地全文检索"])


@router.get("/retrieval/status")
async def status(request: Request, db: DB, user: Me) -> Result[dict]:
    model = vectors.available()
    vec = (ROOT / settings.vector_dir / "chroma.sqlite3").is_file()
    rows = await db.execute(
        select(
            Paper.id,
            Paper.title,
            Paper.folder_id,
            Job.status,
            Job.model,
            Job.dimension,
            Job.strategy,
            Job.sha,
            Paper.sha256,
        )
        .outerjoin(
            Job, (Job.paper_id == Paper.id) & (Job.user_id == user.id) & Job.active
        )
        .where(Paper.user_id == user.id, Paper.deleted_at.is_(None))
        .order_by(Paper.id.desc())
    )
    entries = []
    for i, t, f, s, m, d, policy, sha, original in rows:
        if policy != jobs.strategy() or sha != original:
            s = None
        elif s == "ready" and (
            m != vectors.spec() or d != 1024 or not vec or not model
        ):
            s = "keyword"
        entries.append((i, t, f, s))
    vec_ready = vec and model and any(s == "ready" for _, _, _, s in entries)
    return ok(
        request,
        {
            "model": model,
            "loaded": vectors.loaded,
            "vectors": vec_ready,
            "modes": ["bm25", "vector", "hybrid"] if vec_ready else ["bm25"],
            "papers": [
                {"id": i, "title": t, "folder": f, "status": s}
                for i, t, f, s in entries
            ],
        },
    )


@router.post("/indexes/batch")
async def batch(
    request: Request, db: DB, user: Me, data: Batch
) -> Result[list[Progress]]:
    await jobs.enqueue(db, user.id, data.ids, data.rebuild)
    return ok(request, await jobs.states(db, user.id, data.ids, current=True))


@router.post("/indexes/status")
async def states(
    request: Request, db: DB, user: Me, data: Batch
) -> Result[list[Progress]]:
    return ok(request, await jobs.states(db, user.id, data.ids))


@router.get("/papers/{key}/index")
async def state(request: Request, db: DB, user: Me, key: int) -> Result[Progress]:
    return ok(request, (await jobs.states(db, user.id, [key]))[0])


@router.post("/papers/{key}/index")
async def create(
    request: Request, db: DB, user: Me, key: int, rebuild: bool = False
) -> Result[Progress]:
    await jobs.enqueue(db, user.id, [key], rebuild)
    return ok(request, (await jobs.states(db, user.id, [key], current=True))[0])


@router.delete("/papers/{key}/index")
async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    await readable(db, user.id, key, write=True)
    await jobs.invalidate(db, user.id, {key}, True)
    return ok(request, None)


async def owned(db: DB, uid: int, key: int) -> Job:
    j = await db.scalar(select(Job).where(Job.id == key, Job.user_id == uid))
    if not j:
        raise HTTPException(404, "任务不存在")
    await readable(db, uid, j.paper_id)
    return j


@router.get("/index-jobs/{key}")
async def job(request: Request, db: DB, user: Me, key: int) -> Result[Progress]:
    return ok(request, jobs.progress(await owned(db, user.id, key)))


@router.post("/index-jobs/{key}/cancel")
async def cancel(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    j = await owned(db, user.id, key)
    if j.status in jobs.RUNNING:
        await readable(db, user.id, j.paper_id, write=True)
        await jobs.invalidate(db, user.id, {j.paper_id}, version=key)
    return ok(request, None)


@router.post("/retrieval/search")
async def search(request: Request, db: DB, user: Me, data: Search) -> Result[Results]:
    uid = user.id
    await db.commit()
    return ok(
        request, await retrieve(uid, data.scope, data.query, data.top_k, data.mode)
    )


@router.get("/papers/{key}/evidence/{chunk}")
async def source(
    request: Request, db: DB, user: Me, key: int, chunk: str
) -> Result[Evidence]:
    return ok(request, await locate(db, user.id, key, chunk))
