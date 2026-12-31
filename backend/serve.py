"""Serve the local production bundle and API in one ASGI process."""

import mimetypes
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from app.main import app

# Windows 文件关联有时将 .mjs 注册为 text/plain，浏览器会拒绝 PDF.js worker。
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")


class Site(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            accept = dict(scope["headers"]).get(b"accept", b"")
            if (
                exc.status_code != 404
                or scope["path"].split("/")[1] == "api"
                or Path(path).suffix
                or b"text/html" not in accept
            ):
                raise
            return await super().get_response("index.html", scope)


app.mount(
    "/",
    Site(directory=Path(__file__).resolve().parents[1] / "frontend/dist", html=True),
)
