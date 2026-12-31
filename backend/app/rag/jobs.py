import asyncio
import hashlib
import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import ROOT, settings
from app.core.time import utc_now
from app.db.session import sessions
from app.models.library import Paper
from app.models.retrieval import Chunk, Job
from app.models.user import User
from app.rag import parse, vectors
from app.rag.evidence import Progress
from app.repositories.library import lock_owner, missing
from app.services.pdf_store import paper_path

RUNNING = ("queued", "parsing", "splitting", "loading", "encoding", "verifying")


def strategy() -> str:
    return f"mupdf1.26-line-v1:column-v1:{settings.chunk_size}:{settings.chunk_overlap}"


def check_file(path: Path, sha: str) -> bool:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == sha


async def papers(
    db: AsyncSession, uid: int, ids: list[int], lock: bool = False
) -> list[Paper]:
    stmt = select(Paper).where(
        Paper.user_id == uid, Paper.id.in_(ids), Paper.deleted_at.is_(None)
    )
    rows = list(await db.scalars(stmt.with_for_update() if lock else stmt))
    if len(rows) != len(set(ids)):
        raise missing()
    return rows


async def enqueue(db: AsyncSession, uid: int, ids: list[int], force: bool) -> None:
    await lock_owner(db, uid)
    for p in await papers(db, uid, ids, True):
        jobs = await db.scalars(
            select(Job)
            .where(
                Job.user_id == uid,
                Job.paper_id == p.id,
                (Job.active | Job.status.in_(RUNNING)),
            )
            .with_for_update()
        )
        if any(
            j.status in RUNNING
            or (
                not force
                and (
                    j.status == "ready"
                    and (ROOT / settings.vector_dir / "chroma.sqlite3").is_file()
                    or j.status == "keyword"
                    and not vectors.available()
                )
                and j.dimension == 1024
                and j.model == vectors.spec()
                and j.strategy == strategy()
                and j.sha == p.sha256
            )
            for j in jobs
        ):
            continue
        db.add(
            Job(
                user_id=uid,
                paper_id=p.id,
                sha=p.sha256,
                model=vectors.spec(),
                strategy=strategy(),
                total=p.pages,
            )
        )
    await db.flush()


def progress(j: Job) -> Progress:
    return Progress(
        **{k: getattr(j, k) for k in Progress.model_fields if k != "active"},
        active=j.status if j.active else None,
    )


async def states(
    db: AsyncSession, uid: int, ids: list[int], *, current: bool = False
) -> list[Progress]:
    # 并发提交可能在鉴权时已创建旧快照。写事务内按用户、文献、任务的顺序当前读。
    await papers(db, uid, ids, current)
    stmt = (
        select(Job)
        .where(Job.user_id == uid, Job.paper_id.in_(ids))
        .order_by(Job.id.desc())
    )
    rows = await db.scalars(stmt.with_for_update() if current else stmt)
    result = {}
    for j in rows:
        if j.paper_id not in result:
            result[j.paper_id] = (
                progress(j) if j.status != "removed" else Progress(paper_id=j.paper_id)
            )
        if j.active:
            state = result[j.paper_id]
            state.active = j.status
            if state.id == j.id and (
                j.strategy != strategy()
                or j.model != vectors.spec()
                or j.dimension != 1024
            ):
                state.status = "stale"
                state.error = "分块或模型版本已改变，请重建"
    for state in result.values():
        if state.status == "ready" and (
            not vectors.available()
            or not (ROOT / settings.vector_dir / "chroma.sqlite3").is_file()
        ):
            state.status = "keyword"
            state.active = "keyword"
            state.error = "模型或向量文件不可用，请检查后重建"
    return [result.get(i, Progress(paper_id=i)) for i in ids]


async def invalidate(
    db: AsyncSession,
    uid: int,
    ids: set[int],
    remove: bool = False,
    version: int | None = None,
) -> None:
    from app.rag.search import evict

    stmt = update(Job).where(Job.user_id == uid, Job.paper_id.in_(ids))
    if version is not None:
        stmt = stmt.where(Job.id == version)
    if remove:
        await db.execute(
            stmt.values(
                status="removed", active=False, cleanup=True, ended_at=utc_now()
            )
        )
        await db.execute(
            delete(Chunk).where(Chunk.user_id == uid, Chunk.paper_id.in_(ids))
        )
    else:
        await db.execute(
            stmt.where(Job.status.in_(RUNNING)).values(
                status="cancelled", cleanup=True, ended_at=utc_now()
            )
        )
    evict(uid)


class Stopped(Exception):
    pass


async def step(job: Job, **fields: Any) -> None:
    async with sessions.begin() as db:
        result = await db.execute(
            update(Job)
            .where(Job.id == job.id, Job.status.in_(RUNNING))
            .values(**fields)
        )
        if not result.rowcount:
            raise Stopped
    for k, v in fields.items():
        setattr(job, k, v)


async def publish(job: Job, status: str, error: str | None) -> None:
    from app.rag.search import evict

    async with sessions.begin() as db:
        uid = job.user_id
        await lock_owner(db, uid)
        p = (await papers(db, uid, [job.paper_id], True))[0]
        current = await db.get(Job, job.id, with_for_update=True)
        if not current or current.status not in RUNNING:
            raise Stopped
        if (
            p.sha256 != job.sha
            or current.strategy != strategy()
            or current.model != vectors.spec()
        ):
            raise ValueError
        old = await db.scalar(
            select(Job)
            .where(Job.user_id == uid, Job.paper_id == job.paper_id, Job.active)
            .with_for_update()
        )
        if old and status != "ready":
            current.status = "failed"
            current.error = error or "未提取到正文，已保留旧索引"
            current.cleanup = True
        else:
            if old:
                old.active = False
                old.cleanup = True
            current.active = status in ("ready", "keyword")
            current.status = status
            current.error = error
        current.ended_at = utc_now()
        evict(uid)


async def build(job: Job, p: Paper) -> None:
    path = paper_path(p.user_id, p.storage_key)
    if not await asyncio.to_thread(check_file, path, p.sha256):
        raise ValueError
    pages = []
    for i in range(p.pages):
        pages.append(await asyncio.to_thread(parse.read_page, path, i))
        await step(job, done=i + 1)
    await step(job, status="splitting", done=0)
    skip = parse.headers(pages)
    ids = []
    skipped = 0
    for i, lines in enumerate(pages, 1):
        data = await asyncio.to_thread(parse.chunks, lines, skip)
        if not data:
            skipped += 1
        async with sessions.begin() as db:
            for n, d in enumerate(data):
                key = uuid4().hex
                ids.append(key)
                db.add(
                    Chunk(
                        id=key,
                        user_id=p.user_id,
                        paper_id=p.id,
                        version=job.id,
                        page=i,
                        ordinal=n,
                        **d,
                    )
                )
        await step(job, done=i, chunks=len(ids), skipped=skipped)
    del pages
    if not ids:
        await publish(job, "empty", "没有可提取文字，暂不支持 OCR")
        return
    if not vectors.available():
        await publish(job, "keyword", "本地模型未准备，请下载后重试")
        return
    await step(job, status="loading", total=len(ids), done=0)
    try:
        await asyncio.to_thread(vectors.load)
    except Exception:  # noqa: BLE001
        await publish(job, "keyword", "本地模型加载失败，请校验权重后重试")
        return
    batch = settings.embedding_batch
    for i in range(0, len(ids), batch):
        await step(job, status="encoding", done=i)
        keys = ids[i : i + batch]
        async with sessions() as db:
            texts = dict(
                (
                    await db.execute(
                        select(Chunk.id, Chunk.normalized).where(
                            Chunk.id.in_(keys), Chunk.version == job.id
                        )
                    )
                ).all()
            )
        await asyncio.to_thread(
            vectors.upsert, p.user_id, job.id, keys, [texts[k] for k in keys]
        )
    await step(job, status="verifying", done=len(ids))
    if not await asyncio.to_thread(vectors.verify, p.user_id, job.id, ids):
        raise ValueError
    if not await asyncio.to_thread(check_file, path, p.sha256):
        raise ValueError
    await publish(job, "ready", None)


async def run_one(uid: int | None = None) -> bool:
    async with sessions.begin() as db:
        job = await db.scalar(
            select(Job)
            .where(
                Job.status == "queued", Job.user_id == uid if uid is not None else True
            )
            .order_by(Job.id)
            .limit(1)
            .with_for_update()
        )
        if not job:
            return False
        p = await db.get(Paper, job.paper_id)
        if (
            not p
            or p.deleted_at
            or p.user_id != job.user_id
            or not await db.scalar(select(User.is_active).where(User.id == job.user_id))
        ):
            job.status = "cancelled"
            job.ended_at = utc_now()
            return True
        job.status = "parsing"
        job.started_at = utc_now()
    try:
        await build(job, p)
    except Stopped:
        pass
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("uvicorn.error").warning(
            "index %d %s %s", job.id, job.status, type(exc).__name__
        )
        message = {
            "parsing": "原件缺失、变更或解析失败",
            "splitting": "分块或写入失败，请检查磁盘",
            "loading": "本地模型加载失败，请检查模型文件",
            "encoding": "向量写入失败，请检查模型与存储空间",
        }.get(job.status, "索引校验失败，请重试")
        async with sessions.begin() as db:
            await db.execute(
                update(Job)
                .where(Job.id == job.id, Job.status.in_(RUNNING))
                .values(
                    status="failed", error=message, cleanup=True, ended_at=utc_now()
                )
            )
    return True


async def clean() -> None:
    async with sessions() as db:
        jobs = list(
            await db.scalars(select(Job).where(Job.cleanup, ~Job.active).limit(20))
        )
    for j in jobs:
        await asyncio.to_thread(vectors.remove, j.user_id, j.id)
        async with sessions.begin() as db:
            await db.execute(delete(Chunk).where(Chunk.version == j.id))
            await db.execute(update(Job).where(Job.id == j.id).values(cleanup=False))


async def worker() -> None:
    recovered = False
    while True:
        try:
            if not recovered:
                async with sessions.begin() as db:
                    await db.execute(
                        update(Job)
                        .where(Job.status.in_(RUNNING[1:]))
                        .values(
                            status="failed",
                            error="服务重启，请重试",
                            cleanup=True,
                            ended_at=utc_now(),
                        )
                    )
                recovered = True
            busy = await run_one()
            await clean()
            if busy:
                continue
        except Exception as exc:  # noqa: BLE001
            logging.getLogger("uvicorn.error").warning(
                "index worker %s", type(exc).__name__
            )
            await asyncio.sleep(5)
        await asyncio.sleep(1)
