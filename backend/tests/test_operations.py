from datetime import UTC, datetime
from uuid import uuid4

from httpx import AsyncClient

from app.db.session import sessions
from app.models.ai import Call

from .test_accounts import enter, pytestmark  # noqa: F401


async def test_accounting(client: AsyncClient, account: dict) -> None:
    user = await enter(client, account)
    assert (await client.get("dashboard")).json()["data"]["index"] == {}
    for path in ("admin/events", "admin/system", "admin/ai/calls.csv"):
        assert (await client.get(path)).status_code == 403
    async with sessions.begin() as db:
        for i, (status, total) in enumerate(
            zip(
                [
                    "completed",
                    "completed",
                    "failed",
                    "stopped",
                    "running",
                    "truncated",
                    "completed",
                ],
                [100, 200, None, 30, None, 0, None],
                strict=True,
            )
        ):
            db.add(
                Call(
                    request_id=uuid4().hex,
                    user_id=user["id"],
                    action="synthesis",
                    requested_model="=formula",
                    status=status,
                    error="timeout" if status == "failed" else None,
                    total_tokens=total,
                    input_tokens=2 if i == 6 else None,
                    first_ms=0 if i == 0 else None,
                    started_at=datetime(2024, 2, 29, 0, i, tzinfo=UTC).replace(
                        tzinfo=None
                    )
                    if i < 5
                    else datetime(2024, 3, 1, 0, 0, tzinfo=UTC).replace(tzinfo=None),
                )
            )
    view = (await client.get("ai/calls?error=timeout")).json()["data"]
    assert view["count"] == 1 and view["unknown"] == 1 and view["percent"] == 0
    assert "timeout" in (await client.get("ai/calls.csv?error=timeout")).text
    assert (await client.get("ai/calls?status=running")).json()["data"][
        "percent"
    ] is None
    for n in [1, 5]:
        r = (
            await client.get("ai/calls?start=2024-02-29&end=2024-02-29&size=" + str(n))
        ).json()["data"]
        assert (r["count"], r["finished"], r["percent"], r["tokens"], r["unknown"]) == (
            5,
            4,
            50,
            330,
            2,
        )
        assert r["latency"]["nf"] == 1 and r["latency"]["first"] == 0
    r = (await client.get("ai/calls?start=2024-03-01")).json()["data"]
    assert r["tokens"] == 0 and r["unknown"] == 1 and r["usage"]["input"] == 2
    assert "'=formula" in (await client.get("ai/calls.csv")).text
    assert (
        await client.get("ai/calls?start=2025-02-01&end=2024-01-01")
    ).status_code == 422
    admin = await enter(
        client,
        {
            **account,
            "username": account["username"] + "a",
            "email": "a" + account["email"],
        },
        True,
    )
    assert (await client.get("ai/calls")).json()["data"]["percent"] is None
    assert (await client.get("admin/system")).is_success
    for target, expected in [(admin, "denied"), (user, "success")]:
        res = await client.patch(
            f"admin/users/{target['id']}/status", json={"is_active": False}
        )
        rows = (await client.get("admin/events")).json()["data"]["rows"]
        assert any(
            r["request_id"] == res.json()["request_id"] and r["result"] == expected
            for r in rows
        )


async def test_database_outage(client: AsyncClient, monkeypatch) -> None:
    from app.api.v1 import system

    async def down() -> None:
        raise ConnectionError("private-connection")

    monkeypatch.setattr(system, "check_database", down)
    r = await client.get("health/db")
    assert r.status_code == 503 and "private-connection" not in r.text


async def test_dashboard_recent_across_categories(
    client: AsyncClient, account: dict
) -> None:
    from app.models.chat import Chat

    user = await enter(client, account)
    async with sessions.begin() as db:
        for n in range(10):
            db.add(
                Chat(
                    user_id=user["id"],
                    title=f"conversation {n}",
                    scope={},
                    mode="hybrid",
                    updated_at=datetime(2025, 1, 1, 0, n, tzinfo=UTC).replace(
                        tzinfo=None
                    ),
                )
            )
    data = (await client.get("dashboard")).json()["data"]
    assert data["totals"]["问答"] == 10
    assert [item["title"] for item in data["recent"]] == [
        f"conversation {n}" for n in range(9, 1, -1)
    ]
