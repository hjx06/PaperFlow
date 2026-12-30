from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import Settings, settings
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db import session
from app.main import app
from app.utils.paths import safe_path


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_public() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for url in ("/health", "/system/info"):
            r = await client.get("/api/v1" + url)
            assert r.status_code == 200
            assert r.json()["request_id"] == r.headers["X-Request-ID"]
            assert r.json()["data"]["status"] == "ok"
        assert set(r.json()["data"]) == {"status", "name", "version", "environment"}
        assert (await client.get("/docs")).status_code == 200
        assert (await client.get("/missing")).json()["code"] == 10404
        assert (await client.post("/api/v1/health")).status_code == 405


@pytest.mark.anyio
async def test_no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session, "engine", None)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        r = await client.get("/api/v1/health/db")
        assert r.status_code == 503 and r.json()["data"] is None
        assert (await client.get("/api/v1/health")).status_code == 200


def test_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "jwt_secret", SecretStr("a" * 48))
    token = create_token(7)
    assert decode_token(token) == 7
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token + "x")
    encoded = hash_password("sample")
    assert encoded.startswith("$argon2id") and verify_password("sample", encoded)
    assert not verify_password("wrong", encoded)


def test_config() -> None:
    assert Settings(db_user="", db_password=SecretStr("")).database_url is None
    assert "secret_value" not in repr(Settings(llm_api_key=SecretStr("secret_value")))


def test_paths(tmp_path: Path) -> None:
    assert safe_path(tmp_path, "a.pdf") == tmp_path / "a.pdf"
    for unsafe in ("../private", "C:/windows", "file:stream"):
        with pytest.raises(ValueError):
            safe_path(tmp_path, unsafe)
