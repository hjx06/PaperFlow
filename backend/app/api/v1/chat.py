from datetime import timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.deepseek import configured
from app.api.dependencies import DB, Me
from app.api.v1.auth import ok
from app.db.session import sessions
from app.models.chat import Chat, Citation, Message
from app.rag.evidence import Evidence, Mode, Scope
from app.rag.search import allowed, locate, retrieve
from app.repositories.ai import now, reserve
from app.repositories.library import lock_owner
from app.schemas.library import Input
from app.schemas.system import Result
from app.services.assistant import AssistantResponse
from app.services.dialog import digest, gap, prompt, resolve, shortlist, valid

router = APIRouter(prefix="/chat", tags=["文献问答"])


class Range(Input):
    scope: Scope = Field(default_factory=Scope)
    mode: Mode = "hybrid"


class Ask(Range):
    question: str = Field(min_length=1, max_length=500)


class Rename(Input):
    title: str = Field(min_length=1, max_length=100)


class Confirm(Input):
    ticket: str = Field(pattern="^[a-f0-9]{32}$")
    ids: list[str] = Field(min_length=1, max_length=8)
    confirmed: Literal[True]


def missing() -> HTTPException:
    return HTTPException(404, "会话或来源不存在")


def stale() -> HTTPException:
    return HTTPException(409, "预览已过期或来源已变化，请重新检索")


async def owned(db: AsyncSession, uid: int, key: int, write: bool = False) -> Chat:
    stmt = select(Chat).where(Chat.id == key, Chat.user_id == uid)
    c = await db.scalar(stmt.with_for_update() if write else stmt)
    if not c:
        raise missing()
    return c


def card(c: Chat) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "scope": c.scope,
        "mode": c.mode,
        "updated": c.updated_at,
    }


def payload(m: Message) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "status": m.status,
        "context": m.context,
        "warning": m.warning,
        "ticket": m.ticket
        if m.status == "prepared" and m.expires and m.expires > now()
        else None,
    }


async def checked(db: AsyncSession, uid: int, ref: Citation) -> Evidence:
    e = await locate(db, uid, ref.paper_id, ref.chunk_id)
    if (
        e.page != ref.page
        or e.version != ref.version
        or digest(e) != ref.digest
        or not valid(e)
    ):
        raise stale()
    e.citation = ref.number
    return e


@router.get("/sessions")
async def listing(
    request: Request, db: DB, user: Me, page: int = Query(1, ge=1, le=100000)
) -> Result[dict]:
    rows = list(
        await db.scalars(
            select(Chat)
            .where(Chat.user_id == user.id)
            .order_by(Chat.updated_at.desc(), Chat.id.desc())
            .offset((page - 1) * 20)
            .limit(21)
        )
    )
    return ok(request, {"items": [card(c) for c in rows[:20]], "more": len(rows) > 20})


@router.post("/sessions")
async def create(request: Request, db: DB, user: Me, data: Range) -> Result[dict]:
    await allowed(db, user.id, data.scope)
    c = Chat(
        user_id=user.id,
        title="新会话",
        scope=data.scope.model_dump(exclude_none=True),
        mode=data.mode,
    )
    db.add(c)
    await db.flush()
    await db.refresh(c)
    return ok(request, card(c))


@router.patch("/sessions/{key}")
async def rename(
    request: Request, db: DB, user: Me, key: int, data: Rename
) -> Result[None]:
    c = await owned(db, user.id, key, True)
    c.title = data.title
    return ok(request, None)


@router.delete("/sessions/{key}")
async def remove(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    c = await owned(db, user.id, key, True)
    if await db.scalar(
        select(Message.id)
        .where(Message.chat_id == key, Message.status == "running")
        .with_for_update()
    ):
        raise HTTPException(409, "请先停止生成")
    await db.delete(c)
    return ok(request, None)


@router.get("/sessions/{key}/messages")
async def history(request: Request, db: DB, user: Me, key: int) -> Result[dict]:
    c = await owned(db, user.id, key)
    rows = list(
        await db.scalars(
            select(Message)
            .where(Message.chat_id == key, Message.user_id == user.id)
            .order_by(Message.id)
        )
    )
    messages = {m.id: {**payload(m), "sources": []} for m in rows}
    for ref in await db.scalars(
        select(Citation)
        .where(Citation.message_id.in_(list(messages)))
        .order_by(Citation.number)
    ):
        dest = messages[ref.message_id]
        if dest["status"] not in ("cancelled", "expired"):
            try:
                dest["sources"].append(await checked(db, user.id, ref))
            except HTTPException:
                dest["sources"].append({"citation": ref.number, "invalid": True})
                dest["ticket"] = None
    return ok(
        request,
        {
            "session": card(c),
            "items": list(messages.values()),
            "configured": configured(),
        },
    )


@router.get("/messages/{mid}/citations/{number}")
async def citation(
    request: Request, db: DB, user: Me, mid: int, number: int
) -> Result[Evidence]:
    ref = await db.scalar(
        select(Citation)
        .join(Message, Message.id == Citation.message_id)
        .where(Message.user_id == user.id, Message.id == mid, Citation.number == number)
    )
    if not ref:
        raise missing()
    return ok(request, await checked(db, user.id, ref))


async def stop_pending(db: AsyncSession, key: int) -> None:
    await db.execute(
        update(Message)
        .where(Message.chat_id == key, Message.status == "prepared")
        .values(status="cancelled", ticket=None)
    )


@router.post("/sessions/{key}/cancel")
async def cancel(request: Request, db: DB, user: Me, key: int) -> Result[None]:
    await owned(db, user.id, key, True)
    await stop_pending(db, key)
    return ok(request, None)


@router.post("/sessions/{key}/prepare")
async def prepare(
    request: Request, db: DB, user: Me, key: int, data: Ask
) -> Result[dict]:
    uid = user.id
    await owned(db, uid, key)
    prev = await db.scalar(
        select(Message)
        .where(
            Message.chat_id == key,
            Message.role == "assistant",
            Message.status == "completed",
        )
        .order_by(Message.id.desc())
        .limit(1)
    )
    query, target, history_text = resolve(
        data.question, data.scope, prev.context if prev else {}
    )
    await db.commit()
    # 冷启动和向量召回期间不持有连接。缩小指代范围后仍复核原始范围。
    result = await retrieve(uid, target, query, 10, data.mode)
    choices = shortlist(result.items, result.total > 1)
    issue = gap(query, choices, "相关性较弱" in result.notice)
    notices = [result.notice, issue]
    async with sessions.begin() as tx:
        await lock_owner(tx, uid)
        c = await owned(tx, uid, key, True)
        if await tx.scalar(
            select(Message.id).where(
                Message.chat_id == key, Message.status == "running"
            )
        ):
            raise HTTPException(409, "请等待上一轮结束")
        rows, _ = await allowed(tx, uid, data.scope)
        pool = {p.id: (j, p) for j, p in rows}
        order = (
            data.scope.ids
            if data.scope.ids is not None
            else list(dict.fromkeys(e.paper_id for e in choices))
        )
        found = list(dict.fromkeys(e.paper_id for e in choices))
        if any(i not in pool for i in found):
            raise stale()
        if len(found) < result.total:
            notices.append(
                f"仅找到 {len(found)} / {result.total} 篇的候选，未覆盖文献不能据此作答"
            )
        if data.scope.ids and not target.ids == data.scope.ids and target.ids:
            notices.append("本轮指向第 " + str(order.index(target.ids[0]) + 1) + " 篇")
        scope = data.scope.model_dump(exclude_none=True)
        ctx = {
            "scope": scope,
            "mode": result.mode,
            "history": history_text,
            "topic": history_text
            if history_text and len(data.question) <= 7
            else data.question,
            "order": order,
            "focus": found[0] if len(found) == 1 else None,
            "found": found,
            "indexed": result.indexed,
            "total": result.total,
            "ms": result.elapsed_ms,
            "notice": " · ".join(x for x in notices if x),
            "blocked": bool(issue),
        }
        await stop_pending(tx, key)
        if c.title == "新会话":
            c.title = data.question[:38]
        c.scope = scope
        c.mode = result.mode
        c.updated_at = now()
        m = Message(
            user_id=uid,
            chat_id=key,
            role="user",
            content=data.question,
            status="insufficient" if issue else "prepared",
            context=ctx,
            ticket=None if issue else uuid4().hex,
            expires=now() + timedelta(minutes=10),
        )
        tx.add(m)
        await tx.flush()
        for i, e in enumerate(choices, 1):
            if (
                pool[e.paper_id][0].id != e.version
                or e.page > pool[e.paper_id][1].pages
            ):
                raise stale()
            e.citation = i
            tx.add(
                Citation(
                    message_id=m.id,
                    number=i,
                    paper_id=e.paper_id,
                    chunk_id=e.chunk_id,
                    version=e.version,
                    page=e.page,
                    digest=digest(e),
                )
            )
        return ok(
            request, {**payload(m), "sources": choices, "configured": configured()}
        )


@router.post(
    "/sessions/{key}/stream",
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream(
    request: Request, db: DB, user: Me, key: int, data: Confirm
) -> Response:
    uid = user.id
    await db.commit()
    async with sessions.begin() as tx:
        await lock_owner(tx, uid)
        c = await owned(tx, uid, key, True)
        m = await tx.scalar(
            select(Message)
            .where(
                Message.chat_id == key,
                Message.user_id == uid,
                Message.ticket == data.ticket,
            )
            .with_for_update()
        )
        if not m or m.status != "prepared" or not m.expires or m.expires <= now():
            raise stale()
        ctx = m.context
        rows, _ = await allowed(tx, uid, Scope.model_validate(ctx["scope"]))
        pool = {p.id: (j.id, p.pages) for j, p in rows}
        refs = list(
            await tx.scalars(
                select(Citation)
                .where(Citation.message_id == m.id)
                .order_by(Citation.number)
            )
        )
        selected = []
        for ref in refs:
            if ref.chunk_id not in data.ids:
                continue
            if (
                ref.paper_id not in pool
                or pool[ref.paper_id][0] != ref.version
                or ref.page > pool[ref.paper_id][1]
            ):
                raise stale()
            e = await checked(tx, uid, ref)
            e.citation = len(selected) + 1
            selected.append(e)
        if [e.chunk_id for e in selected] != data.ids:
            raise stale()
        if gap((ctx["history"] + " " + m.content).strip(), selected, False):
            raise HTTPException(409, "所选证据未覆盖问题，请重新选择或检索")
        if not configured():
            raise HTTPException(503, "DeepSeek 未配置，可继续本地查证")
        call = await reserve(tx, uid, request.state.request_id, "rag_qa")
        m.status = "sent"
        m.ticket = None
        c.updated_at = now()
        await tx.execute(delete(Citation).where(Citation.message_id == m.id))
        ids = list(dict.fromkeys(e.paper_id for e in selected))
        answer = Message(
            user_id=uid,
            chat_id=key,
            role="assistant",
            content="",
            status="running",
            request_id=call.request_id,
            context={
                **ctx,
                "found": ids,
                "focus": ids[0] if len(ids) == 1 else None,
                "question": m.content,
            },
        )
        tx.add(answer)
        await tx.flush()
        for e in selected:
            tx.add(
                Citation(
                    message_id=answer.id,
                    number=e.citation,
                    paper_id=e.paper_id,
                    chunk_id=e.chunk_id,
                    version=e.version,
                    page=e.page,
                    digest=digest(e),
                )
            )
        return AssistantResponse(
            request, prompt(m.content, ctx, selected), call, (answer.id, len(selected))
        )
