import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.deepseek import ModelError, configured
from app.core.config import settings
from app.db.session import sessions
from app.models.ai import Call
from app.models.comparison import Member, Run
from app.models.library import Paper
from app.models.retrieval import Chunk
from app.models.review import Review
from app.rag.evidence import Evidence, Scope
from app.rag.search import allowed, evidence, locate
from app.repositories.ai import now, reserve
from app.repositories.library import lock_owner
from app.schemas.comparison import Confirm, Plan
from app.services.comparison import cells, offer, restrict
from app.services.dialog import digest, valid
from app.services.metrics import pairs
from app.services.review import collect


def expired() -> HTTPException:
    return HTTPException(409, "论文、精读或索引已变更，请重新取证")


async def load(
    db: AsyncSession, uid: int, key: int, write: bool = False
) -> tuple[Run, list[Member]]:
    if write:
        await lock_owner(db, uid)
    q = select(Run).where(Run.user_id == uid, Run.id == key)
    r = await db.scalar(q.with_for_update() if write else q)
    if not r:
        raise HTTPException(404, "对比记录不存在")
    ms = list(
        await db.scalars(
            select(Member)
            .where(Member.run_id == key, Member.user_id == uid)
            .order_by(Member.letter)
        )
    )
    return r, ms


async def create(uid: int, plan: Plan) -> int:
    members = []
    for letter, pick in zip("ABCD", plan.members, strict=False):
        pid = pick.paper_id
        if pick.review_id:
            async with sessions() as db:
                review = await db.scalar(
                    select(Review).where(
                        Review.user_id == uid,
                        Review.paper_id == pid,
                        Review.id == pick.review_id,
                        Review.state == "completed",
                    )
                )
                if not review:
                    raise HTTPException(409, f"{letter} 所选报告不可用，请重新选择")
                refs = review.sources
                version = review.version
                mode = review.coverage["mode"]
        else:
            items, refs, coverage = await collect(uid, pid)
            version = items[0].version
            mode = coverage["mode"]
        members.append(
            Member(
                user_id=uid,
                letter=letter,
                paper_id=pid,
                review_id=pick.review_id,
                version=version,
                mode=mode,
                sources=refs,
            )
        )
    async with sessions.begin() as db:
        await lock_owner(db, uid)
        run = Run(
            user_id=uid,
            title=f"{len(members)} 篇文献对比",
            question=plan.question,
            dimensions=plan.dimensions,
            size=len(members),
        )
        await columns(db, run, members, True)
        db.add(run)
        await db.flush()
        for m in members:
            m.run_id = run.id
            db.add(m)
        return run.id


async def columns(
    db: AsyncSession, r: Run, ms: list[Member], strict: bool = False
) -> list[dict]:
    """按整列批量核对论文、报告及分块，不持久化候选原文。"""
    uid = r.user_id
    ids = [m.paper_id for m in ms]
    papers = list(
        await db.scalars(
            select(Paper).where(
                Paper.user_id == uid, Paper.id.in_(ids), Paper.deleted_at.is_(None)
            )
        )
    )
    active = {}
    if papers:
        jobs, _ = await allowed(db, uid, Scope(ids=[p.id for p in papers]))
        active = {p.id: (j.id, p) for j, p in jobs}
    reviews = {
        v.id: v
        for v in await db.scalars(
            select(Review).where(
                Review.id.in_([m.review_id for m in ms if m.review_id]),
                Review.user_id == uid,
                Review.state == "completed",
            )
        )
    }
    chunks = {
        c.id: c
        for c in await db.scalars(
            select(Chunk).where(
                Chunk.user_id == uid,
                Chunk.id.in_([s["chunk_id"] for m in ms for s in m.sources]),
            )
        )
    }
    out = []
    for letter in "ABCD"[: r.size]:
        m = next((m for m in ms if m.letter == letter), None)
        bad = {
            "letter": letter,
            "stale": True,
            "title": "来源失效",
            "paper_id": m.paper_id if m else None,
            "review_id": m.review_id if m else None,
            "version": m.version if m else None,
            "rows": [],
            "sources": {},
            "cells": {},
            "gaps": [],
        }
        out.append(bad)
        if not m or m.paper_id not in active:
            continue
        version, p = active[m.paper_id]
        bad["title"] = p.title
        rev = reviews.get(m.review_id)
        if version != m.version or (
            m.review_id
            and (
                not rev
                or rev.version != version
                or rev.paper_id != p.id
                or rev.sources != m.sources
            )
        ):
            continue
        items = {}
        groups = {}
        for n, ref in enumerate(m.sources, 1):
            c = chunks.get(ref["chunk_id"])
            if not c or c.paper_id != p.id or c.version != version:
                break
            e = evidence(c, p.title, 1, [])
            if not valid(e) or e.page > p.pages or digest(e) != ref["digest"]:
                break
            key = letter + str(n)
            items[key] = e
            groups[key] = ref["group"]
        if not items or len(items) != len(m.sources):
            continue
        report = rev.report if rev else None
        matrix, rows = cells(letter, r.dimensions, items, report, groups)
        bad.update(
            stale=False,
            authors=p.authors,
            year=p.year,
            mode=m.mode,
            cells=matrix,
            rows=rows,
            gaps=report["gaps"] if report else [],
            sources={
                k: {"text": e.text, "page": e.page, "group": groups[k]}
                for k, e in items.items()
            },
        )
    if strict and any(c["stale"] for c in out):
        raise expired()
    return out


def summary(r: Run) -> dict:
    return {
        "id": r.id,
        "title": r.title,
        "size": r.size,
        "state": r.state,
        "updated": r.updated_at,
    }


async def detail(db: AsyncSession, uid: int, key: int) -> dict:
    r, ms = await load(db, uid, key)
    cols = await columns(db, r, ms)
    rows = [row for col in cols for row in col["rows"]]
    findings = []
    if (
        r.state == "completed"
        and len(ms) == r.size
        and not any(c["stale"] for c in cols)
    ):
        for i, meta in enumerate(ms[0].analysis or []):
            parts = [
                m.analysis[i]["part"]
                for m in ms
                if m.analysis and m.analysis[i]["part"]
            ]
            findings.append({**meta, "parts": parts})
            del findings[-1]["part"]
    return {
        **summary(r),
        "dimensions": r.dimensions,
        "question": r.question,
        "columns": cols,
        "pairs": pairs(rows),
        "analysis": findings,
        "configured": configured(),
    }


async def citation(db: AsyncSession, uid: int, key: int, code: str) -> Evidence:
    r, ms = await load(db, uid, key)
    m = next((m for m in ms if m.letter == code[0]), None)
    n = int(code[1:])
    if not m or n > len(m.sources):
        raise HTTPException(404, "引用编号不存在")
    if (await columns(db, r, ms))[ord(m.letter) - 65]["stale"]:
        raise expired()
    s = m.sources[n - 1]
    e = await locate(db, uid, m.paper_id, s["chunk_id"])
    if digest(e) != s["digest"]:
        raise expired()
    e.citation = n
    return e


def stamp(payload: dict) -> dict:
    return {
        "model": settings.llm_model,
        "output": settings.llm_max_tokens,
        "budget": settings.compare_budget,
        "hash": hashlib.sha256(
            json.dumps(payload, ensure_ascii=False).encode()
        ).hexdigest(),
    }


async def prepare(db: AsyncSession, uid: int, key: int) -> dict:
    r, ms = await load(db, uid, key, True)
    if r.state in ("completed", "running"):
        raise HTTPException(409, "已有分析或任务，请另存新版")
    await db.execute(
        update(Run)
        .where(Run.expires < now())
        .values(ticket=None, expires=None, offer=None)
    )
    data = offer(await columns(db, r, ms, True), r.dimensions, r.question)
    r.ticket = uuid4().hex
    r.expires = now() + timedelta(minutes=10)
    r.offer = stamp(data)
    return dict(
        ticket=r.ticket,
        model=settings.llm_model,
        budget=settings.compare_budget,
        output=settings.llm_max_tokens,
        **data,
    )


async def claim(
    db: AsyncSession, uid: int, key: int, body: Confirm, rid: str
) -> tuple[Call, str, list]:
    r, ms = await load(db, uid, key, True)
    if (
        not body.confirmed
        or not r.expires
        or r.expires <= now()
        or r.ticket != body.ticket
        or r.state in ("running", "completed")
    ):
        raise HTTPException(409, "预览已失效或未确认，请重新准备")
    data = offer(await columns(db, r, ms, True), r.dimensions, r.question)
    if stamp(data) != r.offer:
        raise expired()
    prompt = restrict(data, body.keys)
    if not configured():
        raise HTTPException(503, "未配置 DeepSeek，可继续使用本地矩阵")
    call = await reserve(db, uid, rid, "paper_compare")
    r.state = "running"
    r.request_id = rid
    r.ticket = r.expires = r.offer = None
    return call, prompt, r.dimensions


async def publish_analysis(uid: int, key: int, data: list) -> None:
    try:
        async with sessions.begin() as db:
            r, ms = await load(db, uid, key, True)
            if r.state != "running":
                raise expired()
            await columns(db, r, ms, True)
            for m in ms:
                m.analysis = [
                    {
                        **{k: v for k, v in group.items() if k != "parts"},
                        "part": next(
                            (p for p in group["parts"] if p["member"] == m.letter), None
                        ),
                    }
                    for group in data
                ]
            r.state = "completed"
    except HTTPException:
        raise ModelError("stale", "来源变化，未发布综合分析") from None
