"""仅允许专用 MySQL 测试库。每个测试随机命名，只清理该测试产生的行。"""

import asyncio
import secrets
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.security import signing_key
from app.db.session import engine, sessions
from app.main import app
from app.models.library import Paper
from app.models.user import User
from app.schemas.accounts import Registration
from app.services.accounts import attempts, register

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        not settings.db_name.startswith("paperflow_test_"), reason="需要独立测试库"
    ),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def account() -> dict[str, str]:
    name = "pf" + secrets.token_hex(6)
    return {
        "username": name,
        "email": name + "@example.com",
        "password": secrets.token_hex(12) + "Q7",
    }


@pytest.fixture
async def client(
    account: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    assert engine and engine.url.database == settings.db_name
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    (tmp_path / "avatars").mkdir()
    prefix = account["username"]
    attempts.clear()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test/api/v1/",
        headers={"origin": "http://test"},
    ) as c:
        yield c
    async with sessions.begin() as db:
        # 先清理测试文献，避免 MySQL 先级联删除仍被引用的文件夹。
        owners = select(User.id).where(
            User.username.in_([prefix, prefix + "a", prefix + "b", prefix + "x"])
        )
        await db.execute(delete(Paper).where(Paper.user_id.in_(owners)))
        await db.execute(
            delete(User).where(
                User.username.in_([prefix, prefix + "a", prefix + "b", prefix + "x"])
            )
        )
    await engine.dispose()


async def enter(c: AsyncClient, a: dict[str, str], admin: bool = False) -> dict:
    if admin:
        async with sessions.begin() as db:
            await register(db, Registration(**a), admin=True)
    else:
        r = await c.post("auth/register", json=a)
        assert r.status_code == 201 and "password" not in r.text
    r = await c.post(
        "auth/login",
        json={"account": a["email"], "password": a["password"], "remember": True},
    )
    assert r.status_code == 200 and "HttpOnly" in r.headers["set-cookie"]
    data = r.json()["data"]
    c.headers["Authorization"] = "Bearer " + data["access_token"]
    return data["user"]


@pytest.mark.parametrize(
    "field,value,status",
    [
        ("username", "!abc", 422),
        ("email", "bad", 422),
        ("password", "weak", 422),
        ("password", "123456789", 422),
        ("role", "admin", 422),
        ("username", None, 409),
        ("email", None, 409),
    ],
)
async def test_registration(
    client: AsyncClient, account: dict, field: str, value: str | None, status: int
) -> None:
    if value is None:
        await enter(client, account)
        if field == "username":
            account["email"] = "new" + account["email"]
        else:
            account["username"] += "x"
    else:
        account[field] = value
    assert (await client.post("auth/register", json=account)).status_code == status


async def test_concurrent(client: AsyncClient, account: dict) -> None:
    results = await asyncio.gather(
        *(client.post("auth/register", json=account) for _ in range(2))
    )
    assert sorted(r.status_code for r in results) == [201, 409]


@pytest.mark.parametrize(
    "case",
    [
        "current",
        "bad_password",
        "forged",
        "expired",
        "csrf",
        "refresh",
        "logout",
        "profile",
        "password",
        "denied",
        "avatar",
        "bad_image",
        "settings",
        "isolation",
        "throttle",
    ],
)
async def test_session(client: AsyncClient, account: dict, case: str) -> None:
    c = client
    user = await enter(c, account)
    assert user["role"] == "user"
    if case == "current":
        assert (await c.get("auth/me")).json()["data"]["user"] == user
    elif case == "bad_password":
        assert (
            await c.post(
                "auth/login", json={"account": user["username"], "password": "wrong"}
            )
        ).status_code == 401
    elif case in ("forged", "expired"):
        token = jwt.encode(
            {"sub": str(user["id"]), "exp": 1, "iat": 0, "sid": "x"},
            signing_key(),
            algorithm="HS256",
        )
        c.headers["Authorization"] = "Bearer " + (
            token if case == "expired" else "invalid"
        )
        assert (await c.get("auth/me")).status_code == 401
    elif case == "csrf":
        assert (
            await c.post("auth/logout", headers={"origin": "https://example.net"})
        ).status_code == 403
    elif case == "refresh":
        old = c.cookies["pf_refresh"]
        assert (await c.post("auth/refresh")).status_code == 200 and c.cookies[
            "pf_refresh"
        ] != old
        assert (
            await c.post("auth/refresh", headers={"cookie": "pf_refresh=" + old})
        ).status_code == 401
    elif case == "logout":
        assert (await c.post("auth/logout")).status_code == 200
        assert (await c.get("auth/me")).status_code == 401
    elif case == "profile":
        assert (
            await c.patch("users/me", json={"nickname": "林青", "bio": "测试"})
        ).json()["data"]["nickname"] == "林青"
    elif case == "password":
        assert (
            await c.put(
                "users/me/password",
                json={
                    "current_password": account["password"],
                    "new_password": "New" + account["password"],
                },
            )
        ).status_code == 200
        assert (await c.get("users/me")).status_code == 401
    elif case == "denied":
        assert (await c.get("admin/users")).status_code == 403
    elif case == "bad_image":
        assert (
            await c.post(
                "users/me/avatar", files={"file": ("bad.png", b"bad", "image/png")}
            )
        ).status_code == 422
    elif case == "avatar":
        stream = BytesIO()
        Image.new("RGB", (32, 32)).save(stream, "PNG")
        name = (
            await c.post(
                "users/me/avatar", files={"file": ("pic.png", stream.getvalue())}
            )
        ).json()["data"]["avatar"]
        assert (await c.get("users/me/avatar/" + name)).headers[
            "content-type"
        ] == "image/webp"
        assert (await c.delete("users/me/avatar")).status_code == 200
        assert not list((settings.storage_dir / "avatars").iterdir())
    elif case == "settings":
        await c.patch("users/me/settings", json={"theme": "system", "compact": True})
        assert (await c.get("users/me/settings")).json()["data"] == {
            "theme": "system",
            "compact": True,
        }
    elif case == "isolation":
        await enter(
            c,
            {
                **account,
                "username": account["username"] + "b",
                "email": "b" + account["email"],
            },
        )
        assert (await c.get("admin/users/" + str(user["id"]))).status_code == 403
        assert (await c.patch("users/me", json={"id": user["id"]})).status_code == 422
        assert (await c.get("users/me")).json()["data"]["id"] != user["id"]
    elif case == "throttle":
        for _ in range(20):
            r = await c.post(
                "auth/login", json={"account": "missing", "password": "bad"}
            )
        assert r.status_code == 429


async def test_admin(client: AsyncClient, account: dict) -> None:
    c = client
    user = await enter(c, account)
    old = c.headers["Authorization"]
    cookie = c.cookies["pf_refresh"]
    admin = await enter(
        c,
        {
            **account,
            "username": account["username"] + "a",
            "email": "a" + account["email"],
        },
        True,
    )
    url = "admin/users/{}/status"
    assert (
        await c.patch(url.format(admin["id"]), json={"is_active": False})
    ).status_code == 409
    assert (
        await c.patch(url.format(user["id"]), json={"is_active": False})
    ).status_code == 200
    assert (await c.get("users/me", headers={"authorization": old})).status_code == 401
    assert (
        await c.post(
            "auth/login",
            json={"account": account["username"], "password": account["password"]},
        )
    ).status_code == 403
    assert (
        await c.patch(url.format(user["id"]), json={"is_active": True})
    ).status_code == 200
    assert (
        await c.post("auth/refresh", headers={"cookie": "pf_refresh=" + cookie})
    ).status_code == 401
    assert (await c.get("admin/statistics")).status_code == 200


async def test_statistics(client: AsyncClient, account: dict) -> None:
    await enter(client, account, True)
    await enter(
        client,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        True,
    )
    stats = (await client.get("admin/statistics")).json()["data"]
    assert stats["recent"] >= 2
    assert stats["active"] >= 2
    for active, key in [("true", "active"), ("false", "disabled")]:
        result = (
            await client.get("admin/users", params={"active": active, "size": 1})
        ).json()["data"]
        assert stats[key] == result["total"]
        assert len(result["items"]) <= 1
    assert stats["total"] == stats["active"] + stats["disabled"]


async def test_private_avatar(client: AsyncClient, account: dict) -> None:
    """拥有文件名也不能读取他人头像，换图提交后旧文件应消失。"""
    await enter(client, account)
    stream = BytesIO()
    Image.new("RGB", (90, 60)).save(stream, "JPEG")

    async def send() -> str:
        result = await client.post(
            "users/me/avatar", files={"file": ("a.jpg", stream.getvalue())}
        )
        assert result.status_code == 200
        return result.json()["data"]["avatar"]

    old = await send()
    new = await send()
    assert old != new and not (settings.storage_dir / "avatars" / old).exists()
    await enter(
        client,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
    )
    assert (await client.get("users/me/avatar/" + new)).status_code == 404
    assert (await client.delete("users/me/avatar")).status_code == 200
    assert (settings.storage_dir / "avatars" / new).exists()


async def test_rotation_race(client: AsyncClient, account: dict) -> None:
    """相同刷新 Cookie 并发轮换时，只有首个请求能消费原摘要。"""
    await enter(client, account)
    raw = client.cookies["pf_refresh"]
    results = await asyncio.gather(
        *(
            client.post("auth/refresh", headers={"cookie": "pf_refresh=" + raw})
            for _ in range(2)
        )
    )
    assert sorted(r.status_code for r in results) == [200, 401]
