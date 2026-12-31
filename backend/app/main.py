import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.resources import files

import httpx
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse

from app.ai.deepseek import DeepSeek
from app.api.v1 import (
    admin,
    ai,
    auth,
    chat,
    comparison,
    library,
    reader,
    retrieval,
    review,
    users,
    writing,
)
from app.api.v1.system import router
from app.core.config import ROOT, settings
from app.core.exceptions import http_error, invalid
from app.core.logging import log_request
from app.db.session import engine
from app.rag import vectors
from app.rag.jobs import worker
from app.repositories.ai import recover


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    for folder in ("papers", "avatars", "exports", "temp"):
        (ROOT / settings.storage_dir / folder).mkdir(parents=True, exist_ok=True)
    (ROOT / settings.vector_dir).mkdir(parents=True, exist_ok=True)
    try:
        if engine is not None:
            try:
                await recover()
            except Exception:  # noqa: BLE001  协议边界屏蔽携带敏感信息的异常
                logging.getLogger("uvicorn.error").warning(
                    "AI 日志恢复失败，请检查数据库及迁移"
                )
        async with httpx.AsyncClient(trust_env=False) as client:
            app.state.llm = DeepSeek(client)
            vectors.start()
            task = asyncio.create_task(worker()) if engine is not None else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
    finally:
        await asyncio.to_thread(vectors.close)
        if engine is not None:
            await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.10.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)
app.add_exception_handler(HTTPException, http_error)
app.add_exception_handler(RequestValidationError, invalid)
app.middleware("http")(log_request)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
for group in (
    router,
    auth.router,
    users.router,
    admin.router,
    library.router,
    reader.router,
    ai.router,
    retrieval.router,
    chat.router,
    review.router,
    writing.router,
    comparison.router,
):
    app.include_router(group, prefix="/api/v1")
app.mount(
    "/swagger",
    StaticFiles(directory=str(files("swagger_ui") / "static")),
    name="swagger",
)


@app.get("/docs", include_in_schema=False)
async def docs() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="PaperFlow API",
        swagger_js_url="/swagger/swagger-ui-bundle.js",
        swagger_css_url="/swagger/swagger-ui.css",
        swagger_favicon_url="/swagger/favicon-32x32.png",
    )
