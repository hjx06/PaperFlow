from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import select

from app.ai.deepseek import configured
from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.db.session import sessions
from app.models.review import Review
from app.rag.evidence import Evidence
from app.repositories import review as repo
from app.repositories.ai import reserve
from app.repositories.reader import readable
from app.schemas.review import Change, Choice
from app.schemas.system import Result
from app.services.assistant import AssistantResponse
from app.services.review import initial, prompt, validate_tree

router = APIRouter(tags=["精读与导图"])


@router.post("/papers/{pid}/reviews/prepare")
async def preview(request: Request, db: DB, user: Me, pid: int) -> Result[dict]:
    uid = user.id
    await readable(db, uid, pid)
    await db.commit()
    return ok(request, await repo.prepare(uid, pid))


@router.post("/papers/{pid}/mindmaps")
async def outline(
    request: Request, db: DB, user: Me, pid: int, data: Choice
) -> Result[int]:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        r, _, p = await repo.claim(tx, uid, pid, data)
        r.state = "outline"
        r.model = None
        r.tree = initial(p.title, None, r.sources)
        return ok(request, r.id)


@router.post(
    "/papers/{pid}/reviews/stream",
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def generate(
    request: Request, db: DB, user: Me, pid: int, data: Choice
) -> Response:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        r, items, _ = await repo.claim(tx, uid, pid, data)
        if not configured():
            raise HTTPException(503, "DeepSeek 未配置，请使用本地章节提纲")
        call = await reserve(tx, uid, request.state.request_id, "paper_review")
        r.request_id = call.request_id
        r.state = "running"
        return AssistantResponse(request, prompt(items), call, review=(r.id, items))


def summary(r: Review) -> dict:
    return {
        "id": r.id,
        "state": r.state,
        "created": r.created_at,
        "error": r.error,
        "model": r.model,
        "revision": r.revision,
        "paper_id": r.paper_id,
        "version": r.version,
    }


@router.get("/papers/{pid}/reviews")
@router.get("/papers/{pid}/mindmaps")
async def history(
    request: Request, db: DB, user: Me, pid: int, page: int = Query(1, ge=1, le=100000)
) -> Result[dict]:
    p = await readable(db, user.id, pid)
    rows = list(
        await db.scalars(
            select(Review)
            .where(
                Review.user_id == user.id,
                Review.paper_id == pid,
                Review.state != "prepared",
            )
            .order_by(Review.id.desc())
            .offset((page - 1) * 15)
            .limit(16)
        )
    )
    return ok(
        request,
        {
            "items": [summary(r) for r in rows[:15]],
            "more": len(rows) > 15,
            "paper": {
                k: getattr(p, k)
                for k in ("id", "title", "year", "authors", "venue", "doi", "pages")
            },
        },
    )


@router.get("/reviews/{key}")
@router.get("/mindmaps/{key}")
async def detail(request: Request, db: DB, user: Me, key: int) -> Result[dict]:
    r, p = await repo.owned(db, user.id, key)
    if r.state not in ("outline", "completed"):
        raise HTTPException(409, "版本尚未发布")
    return ok(
        request,
        {
            **summary(r),
            "tree": [
                {**n, "title": p.title} if n["id"] == "root" else n for n in r.tree
            ],
            "initial": initial(p.title, r.report, r.sources),
            "report": r.report,
            "refs": [{k: s[k] for k in ("page", "group", "cost")} for s in r.sources],
            "coverage": r.coverage,
            "stale": not await repo.active(db, r),
        },
    )


@router.get("/reviews/{key}/citations/{number}")
async def citation(
    request: Request, db: DB, user: Me, key: int, number: int
) -> Result[Evidence]:
    r, _ = await repo.owned(db, user.id, key)
    if r.state not in ("outline", "completed"):
        raise HTTPException(404, "版本不可用")
    return ok(request, await repo.source(db, r, number))


@router.put("/mindmaps/{key}")
async def save(
    request: Request, db: DB, user: Me, key: int, data: Change
) -> Result[dict]:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        r, p = await repo.owned(tx, uid, key, True)
        if not r.tree or r.revision != data.revision:
            raise HTTPException(409, "其他窗口已保存，请保留本地草稿或重新加载")
        old_refs = {n["id"]: set(n["refs"]) for n in r.tree}
        for number in {
            i
            for node in data.tree
            for i in node.refs
            if i not in old_refs.get(node.id, set()) and i <= len(r.sources)
        }:
            await repo.source(tx, r, number)
        r.tree = validate_tree(
            data,
            initial(p.title, r.report, r.sources),
            len(r.sources),
            not await repo.active(tx, r),
            r.tree,
        )
        r.revision += 1
        return ok(request, {"revision": r.revision, "tree": r.tree})


@router.delete("/reviews/{key}")
async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    r, _ = await repo.owned(db, user.id, key, True)
    if r.state == "running":
        raise HTTPException(409, "请先停止生成")
    await db.delete(r)
    return ok(request, None)


@router.delete("/mindmaps/{key}")
async def reset(
    request: Request, db: DB, user: Me, key: int, revision: int
) -> Result[None]:
    r, p = await repo.owned(db, user.id, key, True)
    if not r.tree or r.revision != revision:
        raise repo.stale()
    if r.report:
        r.tree = initial(p.title, r.report, r.sources)
        r.revision += 1
    else:
        await db.delete(r)
    return ok(request, None)
