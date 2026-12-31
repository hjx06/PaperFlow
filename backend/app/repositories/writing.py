import asyncio
import hashlib
import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import Citation, Message
from app.models.library import Paper
from app.models.reader import Annotation
from app.models.retrieval import Chunk
from app.models.review import Review
from app.models.writing import Draft, Note, Source, Version
from app.rag.evidence import Scope
from app.rag.parse import normalize, read_page
from app.rag.search import allowed, evidence, locate
from app.repositories import comparison, review
from app.repositories.library import lock_owner
from app.schemas.writing import Capture
from app.services.dialog import digest, valid
from app.services.pdf_store import paper_path


def conflict(msg: str = "材料已变化，请重新加载后核对") -> HTTPException:
    return HTTPException(409, msg)


def fingerprint(o: Any) -> str:
    return hashlib.sha256(
        json.dumps(o, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


async def owned(
    db: AsyncSession, uid: int, model: Any, key: int, write: bool = False
) -> Any:
    if write:
        await lock_owner(db, uid)
    stmt = select(model).where(model.user_id == uid, model.id == key)
    obj = await db.scalar(stmt.with_for_update() if write else stmt)
    if not obj:
        raise HTTPException(404, "记录不存在")
    return obj


async def capture(db: AsyncSession, uid: int, b: Capture) -> dict:
    await lock_owner(db, uid)
    kind, pid = b.kind, b.parent
    locs = []
    body = ""
    if kind in ("selection", "annotation"):
        if kind == "annotation":
            a = await owned(db, uid, Annotation, pid)
            paper = a.paper_id
            body = a.note
        else:
            paper = pid
            a = b.selection
        p = await owned(db, uid, Paper, paper)
        if not a or p.deleted_at or a.page > p.pages:
            raise conflict()
        lines = await asyncio.to_thread(
            read_page, paper_path(uid, p.storage_key), a.page - 1
        )

        def overlaps(box: list, r: list) -> bool:
            return min(box[2], r[2]) > max(box[0], r[0]) and min(box[3], r[3]) > max(
                box[1], r[1]
            )

        hits = [
            entry for entry in lines if any(overlaps(entry.box, r) for r in a.rects)
        ]
        if (
            not hits
            or not all(any(overlaps(entry.box, r) for entry in hits) for r in a.rects)
            or normalize(a.quote).replace(" ", "")
            not in normalize("".join(entry.raw for entry in hits)).replace(" ", "")
        ):
            raise conflict("选区与原文不符，请缩短选区重试")
        locs.append(
            (
                paper,
                "1",
                {
                    "page": a.page,
                    "boxes": [list(r) for r in a.rects],
                    "text": a.quote,
                    "section": "阅读摘录",
                    "version": p.sha256,
                    "context": " ".join(entry.raw for entry in hits)[:1800],
                },
            )
        )
    else:
        codes = b.codes
        if kind == "chat":
            m = await owned(db, uid, Message, pid)
            if m.status != "completed" or m.role != "assistant":
                raise conflict()
            refs = {
                str(r.number): r
                for r in await db.scalars(
                    select(Citation).where(Citation.message_id == pid)
                )
            }
            codes = list(refs)
            b.summary = m.content[:12000]
        if kind == "review":
            rev = await owned(db, uid, Review, pid)
            if rev.state != "completed":
                raise conflict()
        if not codes:
            raise conflict("没有有效引用")
        if kind == "comparison":
            detail = await comparison.detail(db, uid, pid)
            cols = {c["letter"]: c for c in detail["columns"]}
        for code in dict.fromkeys(codes):
            if kind == "comparison":
                col = cols.get(code[0])
                if not col or code not in col["sources"]:
                    raise conflict()
                e = await comparison.citation(db, uid, pid, code)
            elif kind == "review" and code.isascii() and code.isdigit():
                e = await review.source(db, rev, int(code))
            elif kind == "chat":
                ref = refs[code]
                e = await locate(db, uid, ref.paper_id, ref.chunk_id)
                if digest(e) != ref.digest:
                    raise conflict()
            elif kind == "chunk":
                e = await locate(db, uid, pid, code)
            else:
                raise conflict()
            locs.append(
                (
                    e.paper_id,
                    code,
                    {
                        "chunk_id": e.chunk_id,
                        "page": e.page,
                        "version": e.version,
                        "digest": digest(e),
                    },
                )
            )
    keys = []
    for paper, code, loc in locs:
        key = fingerprint([uid, kind, pid, code, loc])[:32]
        if not await db.get(Source, key):
            db.add(
                Source(
                    key=key,
                    user_id=uid,
                    paper_id=paper,
                    kind=kind,
                    parent=pid,
                    code=code,
                    locator=loc,
                )
            )
        keys.append(key)
    await db.flush()
    items = await sources(db, uid, keys)
    if len(items) != len(keys):
        raise conflict()
    if not b.separate:
        old = await db.scalar(
            select(Note)
            .where(
                Note.user_id == uid,
                Note.deleted.is_(False),
                func.json_contains(Note.refs, json.dumps(keys)),
                func.json_length(Note.refs) == len(keys),
            )
            .order_by(Note.id.desc())
        )
        if old:
            return {"id": old.id, "duplicate": True}
    title = items[keys[0]]["title"][:128]
    note = Note(
        user_id=uid,
        title=title,
        revision=1,
        refs=keys,
        summary=b.summary,
        body=body,
        tags=[],
        edited=False,
        deleted=False,
        favorite=False,
    )
    db.add(note)
    await db.flush()
    return {"id": note.id, "duplicate": False}


async def sources(db: AsyncSession, uid: int, keys: list[str]) -> dict:
    """按业务类型批查父记录，块按指纹核对。已删除、失效来源只保留空位。"""
    if not keys:
        return {}
    rows = list(
        await db.scalars(
            select(Source).where(Source.user_id == uid, Source.key.in_(keys))
        )
    )
    if not rows:
        return {}
    papers = {
        p.id: p
        for p in await db.scalars(
            select(Paper).where(
                Paper.user_id == uid,
                Paper.deleted_at.is_(None),
                Paper.id.in_({s.paper_id for s in rows}),
            )
        )
    }
    active = {}
    if papers:
        jobs, _ = await allowed(db, uid, Scope(ids=list(papers)))
        active = {p.id: j.id for j, p in jobs}
    chunks = {
        c.id: c
        for c in await db.scalars(
            select(Chunk).where(
                Chunk.user_id == uid,
                Chunk.id.in_([s.locator.get("chunk_id") for s in rows]),
            )
        )
    }
    parents = {}
    for k, cls in [("annotation", Annotation), ("review", Review), ("chat", Message)]:
        ids = {s.parent for s in rows if s.kind == k}
        if ids:
            parents[k] = {
                a.id: a
                for a in await db.scalars(
                    select(cls).where(cls.user_id == uid, cls.id.in_(ids))
                )
            }
    chat_ids = list(parents.get("chat", {}))
    citations = (
        {
            (r.message_id, str(r.number)): r
            for r in await db.scalars(
                select(Citation).where(Citation.message_id.in_(chat_ids))
            )
        }
        if chat_ids
        else {}
    )
    comparisons = {}
    for key in {s.parent for s in rows if s.kind == "comparison"}:
        try:
            run, ms = await comparison.load(db, uid, key)
            cs = await comparison.columns(db, run, ms)
            comparisons[key] = {
                m.letter + str(i): r["chunk_id"]
                for m in ms
                if not cs[ord(m.letter) - 65]["stale"]
                for i, r in enumerate(m.sources, 1)
            }
        except HTTPException:
            continue
    out = {}
    for s in rows:
        p = papers.get(s.paper_id)
        par = parents.get(s.kind, {}).get(s.parent)
        entry = s.locator
        if not p:
            continue
        if s.kind == "annotation" and (
            not par
            or par.paper_id != p.id
            or par.quote != entry["text"]
            or par.rects != entry["boxes"]
        ):
            continue
        if s.kind == "review" and (
            not par
            or par.state != "completed"
            or par.paper_id != p.id
            or int(s.code) > len(par.sources)
            or par.sources[int(s.code) - 1]["chunk_id"] != entry["chunk_id"]
        ):
            continue
        if s.kind == "chat":
            cite = citations.get((s.parent, s.code))
            if (
                not par
                or par.status != "completed"
                or not cite
                or cite.paper_id != p.id
                or cite.chunk_id != entry["chunk_id"]
                or cite.digest != entry["digest"]
            ):
                continue
        if (
            s.kind == "comparison"
            and comparisons.get(s.parent, {}).get(s.code) != entry["chunk_id"]
        ):
            continue
        if entry.get("chunk_id"):
            c = chunks.get(entry["chunk_id"])
            if (
                not c
                or c.paper_id != p.id
                or active.get(p.id) != c.version
                or c.version != entry["version"]
            ):
                continue
            e = evidence(c, p.title, 1, [])
            if not valid(e) or digest(e) != entry["digest"]:
                continue
            loc = dict(**entry, text=e.text, section=e.section, boxes=e.boxes)
        else:
            if entry["version"] != p.sha256:
                continue
            loc = entry
        out[s.key] = dict(
            **loc,
            key=s.key,
            kind=s.kind,
            parent=s.parent,
            code=s.code,
            paper_id=p.id,
            title=p.title,
            authors=p.authors,
            year=p.year,
            venue=p.venue,
            doi=p.doi,
        )
    return out


async def notes(db: AsyncSession, uid: int, ids: list[int]) -> list[Note]:
    rows = {
        n.id: n
        for n in await db.scalars(
            select(Note).where(
                Note.id.in_(ids), Note.user_id == uid, Note.deleted.is_(False)
            )
        )
    }
    if len(rows) != len(ids):
        raise conflict("所选笔记不可用，请重新选择")
    return [rows[k] for k in ids]


def note_view(n: Note, src: dict) -> dict:
    stale = any(k not in src for k in n.refs)
    return {
        "id": n.id,
        "title": n.title,
        "revision": n.revision,
        "topic": n.topic,
        "body": n.body,
        "summary": "" if stale else n.summary,
        "edited": n.edited,
        "refs": n.refs,
        "tags": n.tags,
        "deleted": n.deleted,
        "favorite": n.favorite,
        "updated": n.updated_at,
        "stale": stale,
    }


async def version(db: AsyncSession, d: Draft, v: int = 0) -> dict:
    obj = await db.get(Version, (d.id, v or d.revision))
    if not obj:
        raise HTTPException(404, "找不到该稿件")
    content = json.loads(json.dumps(obj.content))
    # 只分离旧版生成器留下的标签，不能清洗用户手写段落。
    for s in content["sections"]:
        for p in s["paragraphs"]:
            if "kind" not in p:
                label, sep, body = p["text"].partition(" · ")
                if (
                    sep
                    and p["status"] == "AI 归纳，待复核"
                    and label in ("作者陈述", "单篇推断", "综合推断", "分析推断")
                ):
                    p.update(kind=label, text=body)
                elif (
                    sep
                    and p["status"] == "待复核"
                    and label == "摘录未覆盖"
                    and not p["refs"]
                ):
                    p.update(kind="待考证", text=body)
    return content


def save(db: AsyncSession, d: Draft, content: dict, label: str) -> None:
    d.revision += 1
    d.title = content["title"]
    content["revision"] = d.revision
    db.add(Version(draft_id=d.id, revision=d.revision, content=content, label=label))
    d.ticket = d.expires = d.offer = None


def redact(doc: dict, src: dict) -> dict:
    doc["bibliography"] = {
        k: v
        for k, v in doc.get("bibliography", {}).items()
        if k in {str(s["paper_id"]) for s in src.values()}
    }
    for sec in doc["sections"]:
        for p in sec["paragraphs"]:
            if any(k not in src for k in p["refs"]):
                p.update(text="", status="来源失效")
    return doc
