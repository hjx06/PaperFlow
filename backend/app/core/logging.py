import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from app.core.exceptions import failure

logger = logging.getLogger("uvicorn.error")


async def log_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """只记录路由模板，避免把查询参数、文件名和认证头写入日志。"""
    request.state.request_id = uuid4().hex
    start = perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001  全局边界只输出异常类型
        logger.error("id=%s error=%s", request.state.request_id, type(exc).__name__)
        response = failure(request, 500, 20000, "服务器内部错误")
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        "id=%s %s %s %d %.1fms",
        request.state.request_id,
        request.method,
        getattr(request.scope.get("route"), "path", "-"),
        response.status_code,
        (perf_counter() - start) * 1000,
    )
    return response
