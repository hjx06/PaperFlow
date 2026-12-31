from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import func, or_, select, update

from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.db.session import sessions
from app.models.library import Paper
from app.models.reader import Annotation
from app.models.writing import Draft, Note, Source, Topic, Version
from app.repositories import comparison
from app.repositories import writing as repo
from app.repositories.desk import draft_hint
from app.repositories.library import lock_owner
from app.schemas.system import Result
from app.schemas.writing import Capture, Manuscript, Personal, Prepare, Send, TopicName
from app.services import synthesis as ai
from app.services.assistant import AssistantResponse
from app.services.outputs import export

router = APIRouter(tags=["科研笔记与综述"])
Fmt = Literal["md", "docx", "xlsx"]


@router.get("/note-topics")
async def topics(request: Request, db: DB, user: Me) -> Result[list]:
    return ok(
        request,
        [
            {"id": t.id, "name": t.name}
            for t in await db.scalars(
                select(Topic).where(Topic.user_id == user.id).order_by(Topic.name)
            )
        ],
    )


@router.post("/note-topics")
async def new_topic(request: Request, db: DB, user: Me, b: TopicName) -> Result[int]:
    await lock_owner(db, user.id)
    if await db.scalar(
        select(Topic.id).where(Topic.user_id == user.id, Topic.name == b.name)
    ):
        raise repo.conflict("专题已存在")
    obj = Topic(user_id=user.id, name=b.name)
    db.add(obj)
    await db.flush()
    return ok(request, obj.id)


@router.delete("/note-topics/{key}")
async def remove_topic(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    t = await repo.owned(db, user.id, Topic, key, True)
    await db.execute(
        update(Note)
        .where(Note.user_id == user.id, Note.topic == key)
        .values(topic=None, revision=Note.revision + 1)
    )
    await db.delete(t)
    return ok(request, None)


@router.get("/notes/annotations")
async def annotations(
    request: Request, db: DB, user: Me, page: int = Query(1, ge=1)
) -> Result[list]:
    rs = await db.execute(
        select(Annotation, Paper.title)
        .join(Paper, Paper.id == Annotation.paper_id)
        .where(
            Annotation.user_id == user.id,
            Paper.user_id == user.id,
            Paper.deleted_at.is_(None),
        )
        .order_by(Annotation.id.desc())
        .limit(20)
        .offset((page - 1) * 20)
    )
    return ok(
        request,
        [
            {"id": a.id, "title": t, "page": a.page, "text": a.quote, "note": a.note}
            for a, t in rs
        ],
    )


@router.post("/notes/capture")
async def capture(request: Request, db: DB, user: Me, b: Capture) -> Result[dict]:
    return ok(request, await repo.capture(db, user.id, b))


@router.get("/notes")
async def listing(
    request: Request,
    db: DB,
    user: Me,
    page: int = Query(1, ge=1),
    q: str = Query("", max_length=100),
    topic: int | None = None,
    tag: str = "",
    paper: int | None = None,
    kind: str = "",
    favorite: bool = False,
    deleted: bool = False,
) -> Result[dict]:
    stmt = select(Note).where(Note.user_id == user.id, Note.deleted == deleted)
    if favorite:
        stmt = stmt.where(Note.favorite)
    if topic is not None:
        stmt = stmt.where(Note.topic == topic if topic else Note.topic.is_(None))
    if tag:
        stmt = stmt.where(func.json_contains(Note.tags, func.json_quote(tag)))
    if q:
        stmt = stmt.where(
            or_(
                Note.title.contains(q, autoescape=True),
                Note.body.contains(q, autoescape=True),
            )
        )
    if kind == "personal":
        stmt = stmt.where(func.json_length(Note.refs) == 0)
    elif kind == "ai":
        stmt = stmt.where(Note.summary != "")
    if paper or kind not in ("", "personal", "ai"):
        sub = select(Source.key).where(
            Source.user_id == user.id,
            func.json_contains(Note.refs, func.json_quote(Source.key)),
        )
        if paper:
            sub = sub.where(Source.paper_id == paper)
        if kind not in ("", "personal", "ai"):
            sub = sub.where(Source.kind == kind)
        stmt = stmt.where(sub.exists())
    ns = list(
        await db.scalars(
            stmt.order_by(Note.updated_at.desc(), Note.id.desc())
            .limit(16)
            .offset((page - 1) * 15)
        )
    )
    return ok(
        request,
        {
            "items": [
                {
                    "id": n.id,
                    "title": n.title,
                    "updated": n.updated_at,
                    "tags": n.tags,
                    "favorite": n.favorite,
                    "count": len(n.refs),
                    "topic": n.topic,
                }
                for n in ns[:15]
            ],
            "more": len(ns) > 15,
        },
    )


async def validate_refs(db: DB, uid: int, keys: list[str], old: list[str]) -> dict:
    src = await repo.sources(db, uid, keys)
    if set(keys) - set(old) - set(src) or len(keys) != len(set(keys)):
        raise repo.conflict()
    return src


@router.post("/notes")
async def create_note(request: Request, db: DB, user: Me, b: Personal) -> Result[int]:
    await lock_owner(db, user.id)
    if b.topic:
        await repo.owned(db, user.id, Topic, b.topic)
    await validate_refs(db, user.id, b.refs, [])
    n = Note(
        user_id=user.id,
        **b.model_dump(exclude={"revision"}),
        edited=bool(b.summary),
        revision=1,
    )
    db.add(n)
    await db.flush()
    return ok(request, n.id)


@router.put("/notes/{key}")
async def change(
    request: Request, db: DB, user: Me, key: int, b: Personal
) -> Result[int]:
    n = await repo.owned(db, user.id, Note, key, True)
    if n.revision != b.revision:
        raise repo.conflict("另一窗口已保存，请重新载入或另存")
    if b.topic:
        await repo.owned(db, user.id, Topic, b.topic)
    src = await validate_refs(db, user.id, b.refs, n.refs)
    if n.deleted and not b.deleted and len(src) != len(b.refs):
        raise repo.conflict("恢复前请移除已失效引用")
    if n.summary != b.summary or n.refs != b.refs:
        n.edited = True
    for field, value in b.model_dump().items():
        setattr(n, field, value)
    n.revision += 1
    return ok(request, n.revision)


async def load_notes(db: DB, uid: int, ids: list[int]) -> dict:
    ns = await repo.notes(db, uid, ids)
    src = await repo.sources(db, uid, [k for n in ns for k in n.refs])
    return {"notes": [repo.note_view(n, src) for n in ns], "sources": src}


@router.get("/notes/bundle")
async def bundle(
    request: Request,
    db: DB,
    user: Me,
    ids: Annotated[list[int], Query(min_length=1, max_length=50)],
) -> Result[dict]:
    return ok(request, await load_notes(db, user.id, ids))


@router.get("/notes/export")
async def note_export(
    db: DB,
    user: Me,
    fmt: Fmt,
    ids: Annotated[list[int], Query(min_length=1, max_length=50)],
    appendix: bool = True,
) -> Response:
    return export(fmt, await load_notes(db, user.id, ids), appendix)


@router.get("/notes/{key}")
async def get_note(request: Request, db: DB, user: Me, key: int) -> Result[dict]:
    n = await repo.owned(db, user.id, Note, key)
    src = await repo.sources(db, user.id, n.refs)
    return ok(request, {"note": repo.note_view(n, src), "sources": src})


@router.get("/research-sources/{code}")
async def locate(request: Request, db: DB, user: Me, code: str) -> Result[dict]:
    s = (await repo.sources(db, user.id, [code])).get(code)
    if not s:
        raise HTTPException(404, "来源已不可用")
    return ok(request, s)


@router.get("/syntheses")
async def drafts(
    request: Request, db: DB, user: Me, page: int = Query(1, ge=1)
) -> Result[list]:
    return ok(
        request,
        [
            {
                "id": d.id,
                "title": d.title,
                "updated": d.updated_at,
                "question": d.question,
                "revision": d.revision,
            }
            for d in await db.execute(
                select(
                    Draft.id,
                    Draft.title,
                    Draft.updated_at,
                    Draft.revision,
                    draft_hint(),
                )
                .where(Draft.user_id == user.id)
                .order_by(Draft.updated_at.desc(), Draft.id.desc())
                .offset((page - 1) * 15)
                .limit(15)
            )
        ],
    )


async def validate_doc(db: DB, uid: int, b: Manuscript, old: dict) -> dict:
    await repo.notes(db, uid, b.notes)
    src = await validate_refs(db, uid, b.refs, old.get("refs", []))
    if b.multi and len({s["paper_id"] for s in src.values()}) < 2:
        raise repo.conflict("多篇综述需要至少两篇有效来源")
    allowed = {str(s["paper_id"]) for s in src.values()}
    b.bibliography = {k: v for k, v in b.bibliography.items() if k in allowed}
    prev = {p["id"]: p for sec in old.get("sections", []) for p in sec["paragraphs"]}
    for s in b.sections:
        for p in s.paragraphs:
            past = prev.get(p.id)
            if past and (p.text != past["text"] or p.refs != past["refs"]):
                p.status = "已修改，需复核" if p.refs else "个人观点"
            elif not past:
                if p.kind == "待考证" and not p.refs:
                    p.status = "待复核"
                elif p.status != "AI 归纳，待复核" or not p.refs:
                    p.status = "待复核" if p.refs else "个人观点"
            elif p.status != "经人工核对":
                p.status = past["status"]
            if p.status == "经人工核对" and (not p.refs or set(p.refs) - set(src)):
                raise repo.conflict()
    return b.model_dump()


@router.post("/syntheses")
async def create_draft(
    request: Request, db: DB, user: Me, b: Manuscript
) -> Result[int]:
    await lock_owner(db, user.id)
    content = await validate_doc(db, user.id, b, {})
    d = Draft(user_id=user.id, title=b.title, revision=0, state="local")
    db.add(d)
    await db.flush()
    repo.save(db, d, content, "初稿")
    return ok(request, d.id)


@router.put("/syntheses/{key}")
async def write(
    request: Request, db: DB, user: Me, key: int, b: Manuscript
) -> Result[int]:
    d = await repo.owned(db, user.id, Draft, key, True)
    if d.revision != b.revision or d.state == "running":
        raise repo.conflict()
    old = await repo.version(db, d)
    content = await validate_doc(db, user.id, b, old)
    repo.save(db, d, content, "手动保存")
    return ok(request, d.revision)


@router.delete("/syntheses/{key}")
async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    d = await repo.owned(db, user.id, Draft, key, True)
    if d.state == "running":
        raise repo.conflict("请先停止生成")
    await db.delete(d)
    return ok(request, None)


async def read_doc(db: DB, d: Draft, v: int) -> dict:
    doc = await repo.version(db, d, v)
    src = await repo.sources(db, d.user_id, doc["refs"])
    return {"doc": repo.redact(doc, src), "sources": src}


@router.get("/syntheses/{key}")
async def get_doc(
    request: Request, db: DB, user: Me, key: int, v: int = 0
) -> Result[dict]:
    d = await repo.owned(db, user.id, Draft, key)
    data = await read_doc(db, d, v)
    vs = await db.execute(
        select(Version.revision, Version.label, Version.created_at)
        .where(Version.draft_id == key)
        .order_by(Version.created_at.desc(), Version.revision.desc())
    )
    return ok(
        request,
        dict(
            **data,
            state=d.state,
            current=d.revision,
            versions=[{"id": i, "label": entry, "time": t} for i, entry, t in vs],
        ),
    )


@router.post("/syntheses/{key}/restore")
async def restore(
    request: Request, db: DB, user: Me, key: int, v: int, revision: int
) -> Result[int]:
    d = await repo.owned(db, user.id, Draft, key, True)
    if d.revision != revision or d.state == "running":
        raise repo.conflict()
    data = await read_doc(db, d, v)
    doc = data["doc"]
    if len(data["sources"]) != len(doc["refs"]) or (
        v < 0 and doc["revision"] != revision
    ):
        raise repo.conflict("来源失效或工作稿已变化，不能覆盖")
    await repo.notes(db, user.id, doc["notes"])
    repo.save(db, d, doc, "采用候选稿" if v < 0 else "恢复历史")
    return ok(request, d.revision)


@router.post("/syntheses/{key}/prepare")
async def prep(
    request: Request, db: DB, user: Me, key: int, b: Prepare
) -> Result[dict]:
    d = await repo.owned(db, user.id, Draft, key, True)
    return ok(request, await ai.prepare(db, d, b))


@router.delete("/syntheses/{key}/prepare")
async def cancel(
    request: Request, db: DB, user: Me, key: int, ticket: str
) -> Result[None]:
    d = await repo.owned(db, user.id, Draft, key, True)
    if d.ticket == ticket:
        d.ticket = d.offer = d.expires = None
    return ok(request, None)


@router.post("/syntheses/{key}/stream", response_class=Response)
async def stream(request: Request, db: DB, user: Me, key: int, b: Send) -> Response:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        call, prompt, args = await ai.claim(tx, uid, key, b, request.state.request_id)
    return AssistantResponse(request, prompt, call, synthesis=args)


@router.get("/syntheses/{key}/export")
async def draft_export(
    db: DB, user: Me, key: int, fmt: Fmt, v: int = 0, appendix: bool = True
) -> Response:
    d = await repo.owned(db, user.id, Draft, key)
    return export(fmt, await read_doc(db, d, v), appendix)


@router.get("/comparisons/{key}/export")
async def experiment_export(
    db: DB, user: Me, key: int, base: str = Query("A", pattern="^[A-D]$")
) -> Response:
    return export(
        "xlsx",
        {"comparison": await comparison.detail(db, user.id, key), "base": base},
        True,
    )
