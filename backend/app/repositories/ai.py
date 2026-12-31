from datetime import UTC, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import sessions
from app.models.ai import Call
from app.models.chat import Message
from app.models.comparison import Run
from app.models.review import Review
from app.models.writing import Draft
from app.schemas.ai import Filters, Record, Report


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def reserve(db: AsyncSession, uid: int, rid: str, action: str) -> Call:
    # readable(write=True) 已锁定用户。使用当前读，避免复用鉴权时的旧快照。
    start = now()
    recent = list(
        await db.scalars(
            select(Call)
            .where(
                Call.user_id == uid,
                Call.started_at
                >= start - timedelta(seconds=max(60, settings.llm_timeout + 10)),
            )
            .with_for_update()
        )
    )
    if any(c.status == "running" for c in recent):
        raise HTTPException(429, "已有生成任务，请先停止或等待结束")
    if (
        sum(c.started_at > start - timedelta(minutes=1) for c in recent)
        >= settings.llm_per_minute
    ):
        raise HTTPException(429, "本分钟调用次数已达上限，请稍后重试")
    call = Call(
        user_id=uid,
        request_id=rid,
        requested_model=settings.llm_model,
        action=action,
        status="running",
        started_at=start,
    )
    db.add(call)
    await db.flush()
    return call


async def finish(call: Call) -> None:
    call.ended_at = now()
    async with sessions.begin() as db:
        if call.action == "synthesis" and call.status != "completed":
            await db.execute(
                update(Draft)
                .where(Draft.request_id == call.request_id, Draft.state == "running")
                .values(state=call.status)
            )
        if call.action == "paper_compare" and call.status != "completed":
            await db.execute(
                update(Run)
                .where(Run.request_id == call.request_id, Run.state == "running")
                .values(state=call.status)
            )
        if call.action == "paper_review" and call.status != "completed":
            await db.execute(
                update(Review)
                .where(Review.request_id == call.request_id, Review.state == "running")
                .values(
                    state=call.status,
                    error={
                        "stopped": "已停止",
                        "failed": "生成或校验失败",
                        "truncated": "输出截断，未发布",
                    }.get(call.status),
                )
            )
        await db.merge(call)


async def recover() -> None:
    async with sessions.begin() as db:
        await db.execute(
            update(Draft).where(Draft.state == "running").values(state="failed")
        )
        await db.execute(
            update(Run).where(Run.state == "running").values(state="failed")
        )
        await db.execute(
            update(Review)
            .where(Review.state == "running")
            .values(state="failed", error="服务重启，请重新准备")
        )
        await db.execute(
            update(Message)
            .where(Message.status == "running")
            .values(status="failed", warning="服务重启，回答未完成")
        )
        await db.execute(
            update(Call)
            .where(Call.status == "running")
            .values(status="failed", error="restart", ended_at=now())
        )


def criteria(f: Filters, uid: int | None) -> list:
    if f.start and f.end and (f.end < f.start or (f.end - f.start).days >= 366):
        raise HTTPException(422, "请按时间顺序选择不超过 366 天的区间")
    clauses = []
    if uid is not None:
        clauses.append(Call.user_id == uid)
    if f.start:
        clauses.append(Call.started_at >= datetime.combine(f.start, time.min))
    if f.end and f.end.year == 9999:
        raise HTTPException(422, "结束日期超出范围")
    if f.end:
        clauses.append(
            Call.started_at < datetime.combine(f.end, time.min) + timedelta(days=1)
        )
    if f.action:
        clauses.append(Call.action == f.action)
    if f.status:
        clauses.append(Call.status == f.status)
    if f.model:
        clauses.append(or_(Call.model == f.model, Call.requested_model == f.model))
    if f.error:
        clauses.append(Call.error == f.error)
    if f.request_id:
        clauses.append(Call.request_id == f.request_id)
    return clauses


async def summary(db: AsyncSession, f: Filters, uid: int | None = None) -> Report:
    clauses = criteria(f, uid)

    async def grouped(col: object) -> dict:
        return {
            k: v
            for k, v in (
                await db.execute(
                    select(col, func.count()).where(*clauses).group_by(col)
                )
            ).all()
            if k is not None
        }

    states = await grouped(Call.status)
    day = func.date(Call.started_at)
    trend = (
        await db.execute(
            select(
                day,
                func.count(),
                func.sum(Call.total_tokens),
                func.count(Call.total_tokens),
            )
            .where(*clauses)
            .group_by(day)
            .order_by(day.desc())
            .limit(366)
        )
    ).all()
    stats = (
        await db.execute(
            select(
                func.sum(Call.input_tokens),
                func.count(Call.input_tokens),
                func.sum(Call.output_tokens),
                func.count(Call.output_tokens),
                func.avg(Call.first_ms),
                func.count(Call.first_ms),
                func.count(Call.elapsed_ms),
                *(
                    func.count(case((x < 1000, 1)))
                    for x in [Call.first_ms, Call.elapsed_ms]
                ),
                *(
                    func.count(case((x >= 10000, 1)))
                    for x in [Call.first_ms, Call.elapsed_ms]
                ),
            ).where(*clauses)
        )
    ).one()
    count, success, tokens, known, avg = (
        await db.execute(
            select(
                func.count(Call.request_id),
                func.count(case((Call.status == "completed", 1))),
                func.sum(Call.total_tokens),
                func.count(Call.total_tokens),
                func.avg(Call.elapsed_ms),
            ).where(*clauses)
        )
    ).one()
    rows = await db.scalars(
        select(Call)
        .where(*clauses)
        .order_by(Call.started_at.desc(), Call.request_id)
        .offset((f.page - 1) * f.size)
        .limit(f.size)
    )
    finished = count - states.get("running", 0)

    def dist(n: int, a: int, b: int) -> list[int]:
        return [a, n - a - b, b]

    return Report(
        refreshed=now(),
        finished=finished,
        percent=round(100 * success / finished, 2) if finished else None,
        states=states,
        modules=await grouped(Call.action),
        errors=await grouped(Call.error),
        usage={
            "input": int(stats[0]) if stats[1] else None,
            "output": int(stats[2]) if stats[3] else None,
            "missing_in": count - stats[1],
            "missing_out": count - stats[3],
        },
        latency={
            "first": float(stats[4]) if stats[5] else None,
            "nf": stats[5],
            "ne": stats[6],
            "first_bins": dist(stats[5], stats[7], stats[9]),
            "elapsed_bins": dist(stats[6], stats[8], stats[10]),
        },
        trend=[
            {
                "day": str(d),
                "count": n,
                "tokens": int(t) if k else None,
                "unknown": n - k,
            }
            for d, n, t, k in reversed(trend)
        ],
        count=count,
        successes=success or 0,
        tokens=tokens,
        unknown=count - known,
        avg_ms=avg,
        rows=[Record.model_validate(r) for r in rows],
    )
