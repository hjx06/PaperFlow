from typing import Annotated, get_args

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.ai.deepseek import configured
from app.api.dependencies import DB, Admin, Me
from app.api.v1.auth import ok
from app.core.config import settings
from app.repositories import ai, reader
from app.schemas.ai import Action, Availability, Filters, Report, Selection
from app.schemas.system import Result
from app.services.assistant import AssistantResponse

router = APIRouter(tags=["选段助手"])


@router.get("/ai/status", summary="仅检查配置，不探测模型")
async def status(request: Request, user: Me) -> Result[Availability]:
    enabled = configured()
    return ok(
        request,
        Availability(
            configured=enabled,
            model=settings.llm_model if enabled else None,
            actions=list(get_args(Action)) if enabled else [],
            selection_limit=settings.llm_selection_limit,
            question_limit=settings.llm_question_limit,
            per_minute=settings.llm_per_minute,
        ),
    )


@router.post(
    "/papers/{key}/ai/stream",
    summary="发送已确认的选段，返回 SSE",
    response_class=Response,
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
        429: {"model": Result[None]},
        503: {"model": Result[None]},
    },
)
async def stream(
    request: Request, db: DB, user: Me, key: int, data: Selection
) -> Response:
    await reader.readable(db, user.id, key, write=True, page=data.page)
    if not configured():
        raise HTTPException(503, "AI 未配置，请联系管理员核对密钥和模型")
    call = await ai.reserve(db, user.id, request.state.request_id, data.action)
    return AssistantResponse(request, data, call)


@router.get("/ai/calls", summary="个人调用记录")
async def personal(
    request: Request, db: DB, user: Me, f: Annotated[Filters, Query()]
) -> Result[Report]:
    return ok(request, await ai.summary(db, f, user.id))


@router.get("/admin/ai/calls", summary="全站调用统计与脱敏记录")
async def overview(
    request: Request, db: DB, user: Admin, f: Annotated[Filters, Query()]
) -> Result[Report]:
    return ok(request, await ai.summary(db, f))


async def export_calls(db: DB, f: Filters, uid: int | None) -> Response:
    import csv
    from io import StringIO

    from sqlalchemy import select

    from app.models.ai import Call

    fields = [
        "request_id",
        "action",
        "requested_model",
        "model",
        "status",
        "error",
        "started_at",
        "ended_at",
        "first_ms",
        "elapsed_ms",
        "input_tokens",
        "output_tokens",
        "total_tokens",
    ]
    rows = await db.scalars(
        select(Call)
        .where(*ai.criteria(f, uid))
        .order_by(Call.started_at.desc(), Call.request_id)
        .limit(5000)
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(fields)

    def safe(v: object) -> str:
        if v is None:
            return ""
        s = str(v).replace("\n", " ").replace("\r", " ")
        return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s

    for r in rows:
        writer.writerow([safe(getattr(r, k)) for k in fields])
    return Response(
        buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=calls.csv",
        },
    )


@router.get("/ai/calls.csv")
async def personal_csv(db: DB, user: Me, f: Annotated[Filters, Query()]) -> Response:
    return await export_calls(db, f, user.id)


@router.get("/admin/ai/calls.csv")
async def all_csv(db: DB, user: Admin, f: Annotated[Filters, Query()]) -> Response:
    return await export_calls(db, f, None)


@router.get("/dashboard")
async def dashboard(request: Request, db: DB, user: Me) -> Result[dict]:
    from app.repositories.desk import overview

    return ok(request, await overview(db, user.id))
