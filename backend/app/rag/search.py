import asyncio
import math
import re
from collections import Counter, OrderedDict
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import sessions
from app.models.library import Folder, Paper
from app.models.retrieval import Chunk, Job
from app.models.user import User
from app.rag import vectors
from app.rag.evidence import Evidence, Mode, Results, Scope
from app.rag.jobs import papers, strategy
from app.rag.parse import normalize
from app.repositories.library import group

Corpus = dict[str, Counter[str]]
cache: OrderedDict[tuple[int, int], Corpus] = OrderedDict()


def evict(uid: int) -> None:
    for k in list(cache):
        if k[0] == uid:
            cache.pop(k, None)


def terms(text: str) -> list[str]:
    result = []
    for token in re.findall(
        r"[\u3400-\u9fff]+|[a-z0-9]+(?:[.-][a-z0-9]+)*", normalize(text).casefold()
    ):
        if "\u3400" <= token[0] <= "\u9fff" and len(token) > 1:
            result.extend(token[i : i + 2] for i in range(len(token) - 1))
        elif token not in {
            "the",
            "of",
            "to",
            "and",
            "a",
            "is",
            "in",
            "how",
            "what",
            "on",
            "for",
            "are",
            "was",
            "which",
        }:
            result.append(token)
    return result


def tokenize(rows: list[tuple[str, str]]) -> Corpus:
    return {key: Counter(terms(text)) for key, text in rows}


async def corpus(uid: int, versions: list[int]) -> Corpus:
    result = {}
    for v in versions:
        key = (uid, v)
        if key not in cache:
            async with sessions() as db:
                rows = [
                    (i, t)
                    for i, t in await db.execute(
                        select(Chunk.id, Chunk.normalized).where(
                            Chunk.user_id == uid, Chunk.version == v
                        )
                    )
                ]
            cache[key] = await asyncio.to_thread(tokenize, rows)
            if len(cache) > 64:
                cache.popitem(last=False)
        result.update(cache[key])
    return result


def bm25(docs: Corpus, query: str, k: int) -> list[str]:
    n = len(docs)
    if not n:
        return []
    avg = sum(c.total() for c in docs.values()) / n or 1
    score: Counter[str] = Counter()
    for term in sorted(set(terms(query))):
        df = sum(term in c for c in docs.values())
        idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
        for key, c in docs.items():
            tf = c[term]
            if tf:
                score[key] += (
                    idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * c.total() / avg))
                )
    return sorted(score, key=lambda i: (-score[i], i))[:k]


def fuse(routes: dict[str, list[str]]) -> list[str]:
    scores: Counter[str] = Counter()
    for ids in routes.values():
        for rank, key in enumerate(ids, 1):
            scores[key] += 1 / (60 + rank)
    return sorted(scores, key=lambda i: (-scores[i], i))


async def allowed(
    db: AsyncSession, uid: int, scope: Scope
) -> tuple[list[tuple[Job, Paper]], int]:
    if not await db.scalar(select(User.is_active).where(User.id == uid)):
        raise HTTPException(401, "账号已失效")
    stmt = select(Paper).where(Paper.user_id == uid, Paper.deleted_at.is_(None))
    if scope.ids is not None:
        await papers(db, uid, scope.ids)
        stmt = stmt.where(Paper.id.in_(scope.ids))
    if scope.folder is not None:
        await group(db, uid, Folder, scope.folder)
        stmt = stmt.where(Paper.folder_id == scope.folder)
    pool = {p.id: p for p in await db.scalars(stmt)}
    jobs = await db.scalars(
        select(Job).where(
            Job.user_id == uid,
            Job.paper_id.in_(pool),
            Job.active,
            Job.strategy == strategy(),
        )
    )
    return [
        (j, pool[j.paper_id]) for j in jobs if j.sha == pool[j.paper_id].sha256
    ], len(pool)


def evidence(row: Chunk, title: str, rank: int, channels: list[str]) -> Evidence:
    return Evidence(
        title=title,
        chunk_id=row.id,
        version=row.version,
        paper_id=row.paper_id,
        page=row.page,
        section=row.section,
        text=row.text,
        boxes=[m[4] for m in row.mapping],
        citation=rank,
        channels=channels,
    )


async def locate(db: AsyncSession, uid: int, pid: int, key: str) -> Evidence:
    rows, _ = await allowed(db, uid, Scope(ids=[pid]))
    row = await db.scalar(
        select(Chunk).where(
            Chunk.user_id == uid, Chunk.paper_id == pid, Chunk.id == key
        )
    )
    if not row or not rows or row.version != rows[0][0].id:
        raise HTTPException(404, "证据已失效，请重新检索")
    return evidence(row, rows[0][1].title, 1, [])


async def retrieve(
    user: int, scope: Scope, query: str, top_k: int = 5, mode: Mode = "hybrid"
) -> Results:
    start = perf_counter()
    query = normalize(query)
    if (
        not query
        or len(query) > 500
        or not 1 <= top_k <= 10
        or mode not in ("hybrid", "vector", "bm25")
    ):
        raise HTTPException(422, "请检查检索条件")
    async with sessions() as db:
        rows, total = await allowed(db, user, scope)
    versions = [j.id for j, _ in rows]
    ready = [
        j.id
        for j, _ in rows
        if j.status == "ready"
        and j.model == vectors.spec()
        and j.dimension == 1024
        and j.metric == "cosine"
    ]
    routes = {}
    notice = []
    k = settings.retrieval_candidates
    if not versions:
        notice.append("此范围暂无可用索引")
    elif len(rows) < total:
        notice.append(f"{total - len(rows)} 篇尚未建立可用索引")
    if versions and mode != "bm25":
        if not vectors.available() or not ready:
            raise HTTPException(409, "仅关键词可用，请准备模型并重建索引")
        if len(ready) < len(rows):
            notice.append("部分文献没有兼容的向量索引")
        try:
            pairs = await asyncio.to_thread(vectors.nearest, user, ready, query, k)
        except Exception:  # noqa: BLE001
            raise HTTPException(
                503, "向量不可用，请检查模型和存储后重建，或选择关键词"
            ) from None
        if len(pairs) < min(k, sum(j.chunks for j, _ in rows if j.id in ready)):
            raise HTTPException(409, "向量缺失，请重建索引")
        routes["vector"] = [key for key, score in pairs if score >= 0.42]
        if pairs and pairs[0][1] < 0.55:
            notice.append("语义相关性较弱，请核对原文")
    if versions and mode != "vector":
        routes["bm25"] = await asyncio.to_thread(
            bm25, await corpus(user, versions), query, k
        )
    ranked = fuse(routes)
    items = []
    seen: set[tuple] = set()
    if ranked:
        # 推理期间可能发生回收、移动或重建。重新开启事务并核验版本。
        async with sessions() as db:
            current, _ = await allowed(db, user, scope)
            titles = {j.id: p.title for j, p in current}
            hits = {
                c.id: c
                for c in await db.scalars(
                    select(Chunk).where(
                        Chunk.id.in_(ranked),
                        Chunk.user_id == user,
                        Chunk.version.in_(titles.keys()),
                    )
                )
            }
            for key in ranked:
                c = hits.get(key)
                if not c:
                    continue
                locations = {(c.paper_id, c.page, tuple(m[4])) for m in c.mapping}
                if len(locations & seen) > 0.5 * len(locations):
                    continue
                seen.update(locations)
                items.append(
                    evidence(
                        c,
                        titles[c.version],
                        len(items) + 1,
                        [r for r, ids in routes.items() if key in ids],
                    )
                )
                if len(items) >= top_k:
                    break
    if versions and not items:
        notice.append("未找到相关片段")
    return Results(
        items=items,
        mode=mode,
        indexed=len(ready if mode == "vector" else versions),
        total=total,
        notice=" · ".join(notice),
        elapsed_ms=round((perf_counter() - start) * 1000, 2),
    )
