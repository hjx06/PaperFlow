# ruff: noqa: F811
import asyncio
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import delete, select, update

from app.db.session import sessions
from app.models.library import Paper
from app.models.review import Review
from app.repositories.ai import now
from app.services.review import GROUPS, heading

from .test_accounts import enter, pytestmark  # noqa:F401
from .test_ai import Bytes, provider  # noqa:F401
from .test_retrieval import build, paper  # noqa:F401


async def prep(c: httpx.AsyncClient, pid: int) -> tuple[int, dict]:
    r = await c.post(f"papers/{pid}/reviews/prepare")
    assert r.status_code == 200
    data = r.json()["data"]
    return data["id"], {
        "confirmed": True,
        "ticket": data["ticket"],
        "ids": [e["chunk_id"] for e in data["items"]],
    }


def response(case: str) -> httpx.Response:
    row = {"text": "研究问题", "kind": "author", "refs": [1]}
    obj = {
        **dict.fromkeys(GROUPS, []),
        "version": 1,
        "summary": [row],
        "results": [
            {
                "dataset": "test",
                "setting": "",
                "method": "",
                "metric": "F1",
                "value": "99",
                "unit": "%",
                "refs": [1],
            }
        ],
    }
    if case == "inline":
        row["text"] = "结论 [99]"
    if case == "version":
        obj["version"] = True
    if case == "missing":
        del obj["methods"]
    if case == "type":
        row["text"] = 123
    if case in ["empty", "duplicate", "outside"]:
        row["refs"] = {"empty": [], "duplicate": [1, 1], "outside": [2]}[case]
    raw = json.dumps(obj) if case != "invalid" else "not JSON"
    body = "".join(
        "data: " + json.dumps({"choices": [{"delta": {"content": s}}]}) + "\n\n"
        for s in (raw[:8], raw[8:])
    )
    reason = "length" if case == "truncated" else "stop"
    body += (
        'data: {"choices":[{"delta":{},"finish_reason":"'
        + reason
        + '"}]}\n\ndata: [DONE]\n\n'
    )
    return httpx.Response(
        200, stream=Bytes(body), headers={"content-type": "text/event-stream"}
    )


@pytest.mark.parametrize(
    "case",
    [
        "version",
        "inline",
        "missing",
        "type",
        "invalid",
        "outside",
        "empty",
        "duplicate",
        "truncated",
        "ok",
    ],
)
async def test_review_stream(
    client: httpx.AsyncClient, paper: int, provider: list, case: str
) -> None:
    calls = []

    async def respond(req: httpx.Request) -> httpx.Response:
        calls.append(json.loads(req.content))
        return response(case)

    provider.append(respond)
    c = client
    url = f"papers/{paper}/reviews/stream"
    await build(c, paper)
    k, b = await prep(c, paper)
    await c.delete(f"reviews/{k}")
    assert (await c.post(url, json=b)).status_code == 409
    k, b = await prep(c, paper)
    assert (
        await c.post(url, json={**b, "text": "fake"})
    ).status_code == 422 and not calls
    for fields in ({"confirmed": 1}, {"confirmed": False}, {"ids": b["ids"] * 2}):
        assert (await c.post(url, json={**b, **fields})).status_code == 422
    assert not calls
    rs = await asyncio.gather(c.post(url, json=b), c.post(url, json=b))
    assert sorted(r.status_code for r in rs) == [200, 409] and len(calls) == 1
    assert "event: delta" not in "".join(r.text for r in rs)
    report = (await c.get("ai/calls?action=paper_review")).json()["data"]
    assert report["count"] == report["unknown"] == 1
    r = await c.get(f"reviews/{k}")
    if case == "ok":
        assert r.json()["data"]["report"]["results"][0]["pending"]
        assert (await c.get(f"reviews/{k}/citations/1")).json()["data"][
            "paper_id"
        ] == paper
        k2, b2 = await prep(c, paper)
        case = "invalid"
        await c.post(url, json=b2)
        assert (await c.get(f"reviews/{k2}")).status_code == 409
        assert (await c.get(f"reviews/{k}")).is_success
    else:
        assert r.status_code == 409


@pytest.mark.parametrize("case", ["expired", "trash", "removed", "changed", "fake"])
async def test_guard(
    client: httpx.AsyncClient, paper: int, provider: list, case: str
) -> None:
    await build(client, paper)
    k, b = await prep(client, paper)
    if case == "expired":
        async with sessions.begin() as db:
            await db.execute(
                update(Review)
                .where(Review.id == k)
                .values(expires=now() - timedelta(seconds=1))
            )
    if case == "trash":
        await client.delete(f"papers/{paper}")
    if case == "removed":
        await client.delete(f"papers/{paper}/index")
    if case == "fake":
        b["ids"] = ["fake"]
    if case == "changed":
        async with sessions.begin() as db:
            await db.execute(
                update(Paper).where(Paper.id == paper).values(title="Changed")
            )
    assert (
        await client.post(f"papers/{paper}/reviews/stream", json=b)
    ).status_code in (404, 409)
    assert not (await client.get("ai/calls?action=paper_review")).json()["data"][
        "count"
    ]


async def test_outline(client: httpx.AsyncClient, paper: int) -> None:
    c = client
    pid = f"papers/{paper}"
    assert (await c.post(pid + "/reviews/prepare")).status_code == 409
    await build(c, paper)
    k, b = await prep(c, paper)
    assert (await c.post(pid + "/reviews/stream", json=b)).status_code == 503
    assert (await c.post(pid + "/mindmaps", json=b)).is_success
    path = f"mindmaps/{k}"
    tree = (await c.get(path)).json()["data"]["tree"]
    for bad in [
        tree[1:],
        tree + [tree[0]],
        [tree[0], {**tree[1], "parent": "missing"}],
        [tree[0], {**tree[1], "parent": tree[1]["id"]}],
        [tree[0], {**tree[1], "refs": [2]}],
    ]:
        assert (await c.put(path, json={"revision": 1, "tree": bad})).status_code == 422
    tree[1]["note"] = "补充"
    payload = {"revision": 1, "tree": tree}
    assert (await c.put(path, json=payload)).json()["data"]["tree"][1]["edited"]
    assert (await c.put(path, json=payload)).status_code == 409
    await c.delete(pid)
    assert (await c.get(path)).status_code == 404
    await c.post(pid + "/restore")
    assert not (await c.get(path)).json()["data"]["stale"]
    await c.delete(pid + "/index")
    assert (await c.get(path)).json()["data"]["stale"]
    async with sessions.begin() as db:
        await db.execute(delete(Paper).where(Paper.id == paper))
        assert not await db.scalar(select(Review.id).where(Review.id == k))


@pytest.mark.parametrize("admin", [True, False])
async def test_private(
    client: httpx.AsyncClient, paper: int, account: dict, admin: bool
) -> None:
    c = client
    await build(c, paper)
    k, b = await prep(c, paper)
    await c.post(f"papers/{paper}/mindmaps", json=b)
    await enter(
        c,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        admin,
    )
    for url in [
        f"papers/{paper}/reviews",
        f"reviews/{k}",
        f"mindmaps/{k}",
        f"reviews/{k}/citations/1",
    ]:
        assert (await c.get(url)).status_code == 404
    assert (await c.delete(f"reviews/{k}")).status_code == 404


async def test_sections() -> None:
    assert heading("3.2 Methods") == "方法"
    assert heading("5. 局限性") == "局限"
    assert heading("Introduction") == "引言"
    assert heading("IV. Discussion") == "讨论"
    assert heading("References") == "参考文献"


@pytest.mark.parametrize(
    ("raw_value", "unit", "pending"),
    [
        ("87%.", "%", False),
        ("87 %。", "%", False),
        ("-87%", "%", True),
        ("−87%", "%", True),
        ("187%", "%", True),
        ("87 %", "", True),
        ("87.5%", "", True),
    ],
)
async def test_metric_boundaries(raw_value: str, unit: str, pending: bool) -> None:
    from app.rag.evidence import Evidence
    from app.services.review import parse_report

    source = Evidence(
        paper_id=1,
        section=None,
        title="Metro",
        chunk_id="test",
        version=1,
        page=4,
        boxes=[(1, 1, 2, 2)],
        text=f"Metro test Model A F1 {raw_value}",
        citation=1,
        channels=["bm25"],
    )
    report = {
        **dict.fromkeys(GROUPS, []),
        "version": 1,
        "summary": [{"text": "实验", "kind": "author", "refs": [1]}],
        "results": [
            {
                "dataset": "Metro",
                "setting": "test",
                "method": "Model A",
                "metric": "F1",
                "value": "87",
                "unit": unit,
                "refs": [1],
            }
        ],
    }
    assert (
        parse_report(json.dumps(report), [source])["results"][0]["pending"] is pending
    )
