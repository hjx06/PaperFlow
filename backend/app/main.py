from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.resources import files

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse

from app.api.v1 import admin, auth, library, reader, users
from app.api.v1.system import router
from app.core.config import ROOT, settings
from app.core.exceptions import http_error, invalid
from app.core.logging import log_request
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    for folder in ("papers", "avatars", "exports", "temp"):
        (ROOT / settings.storage_dir / folder).mkdir(parents=True, exist_ok=True)
    (ROOT / settings.vector_dir).mkdir(parents=True, exist_ok=True)
    try:
        yield
    finally:
        if engine is not None:
            await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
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
