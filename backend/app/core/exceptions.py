from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.schemas.system import Result


def failure(
    request: Request,
    status: int,
    code: int,
    message: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = Result(
        data=None, request_id=request.state.request_id, code=code, message=message
    )
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    return failure(
        request,
        exc.status_code,
        10000 + exc.status_code,
        str(exc.detail),
        dict(exc.headers or {}),
    )


async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    return failure(request, 422, 10001, "请求参数错误")
