# ruff: noqa: F811
import asyncio
import json
from datetime import timedelta

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import update

from app.db.session import sessions
from app.models.chat import Message
from app.rag.evidence import Scope
from app.repositories.ai import now
from app.services.dialog import gap, resolve, validate

from .test_accounts import enter, pytestmark  # noqa: F401
from .test_ai import provider, reply  # noqa: F401
from .test_retrieval import build, paper  # noqa: F401


async def session(c: httpx.AsyncClient) -> str:
    r = await c.post("chat/sessions", json={})
    return "chat/sessions/" + str(r.json()["data"]["id"])


async def preview(c: httpx.AsyncClient, url: str, scope: dict) -> dict:
    r = await c.post(
        url + "/prepare", json={"question": "PaperFlow", "mode": "bm25", "scope": scope}
    )
    assert r.status_code == 200
    return r.json()["data"]


def confirm(data: dict) -> dict:
    return {
        "ticket": data["ticket"],
        "ids": [e["chunk_id"] for e in data["sources"]],
        "confirmed": True,
    }


async def test_flow(client: httpx.AsyncClient, paper: int, provider: list) -> None:
    c = client
    url = await session(c)
    hits = []

    async def respond(req: httpx.Request) -> httpx.Response:
        hits.append(json.loads(req.content))
        return reply(usage=False)

    provider.append(respond)
    assert not (await preview(c, url, {}))["ticket"]
    await build(c, paper)
    assert not (await preview(c, url, {"ids": []}))["ticket"]
    data = await preview(c, url, {"ids": [paper]})
    post = url + "/stream"
    await c.post(url + "/cancel")
    assert (await c.post(post, json=confirm(data))).status_code == 409
    data = await preview(c, url, {})
    body = confirm(data)
    assert (await c.post(post, json={**body, "text": "fake"})).status_code == 422
    assert (await c.post(post, json={**body, "ids": ["fake"]})).status_code == 409
    assert not hits
    responses = await asyncio.gather(c.post(post, json=body), c.post(post, json=body))
    assert sorted(r.status_code for r in responses) == [200, 409] and len(hits) == 1
    obj = json.loads(hits[0]["messages"][1]["content"])
    assert obj["证据"] == [
        {
            "编号": 1,
            "来源": 1,
            "物理页": 1,
            "章节": None,
            "原文": data["sources"][0]["text"],
        }
    ]
    m = (await c.get(url + "/messages")).json()["data"]["items"][-1]
    assert m["status"] == "completed" and "没有有效引用" in m["warning"]
    link = f"chat/messages/{m['id']}/citations/1"
    assert (await c.get(link)).json()["data"]["boxes"]
    assert (await c.get(link + "0")).status_code == 404
    assert (await build(c, paper, True))["status"] == "failed"
    assert (await c.get(link)).status_code == 200
    await c.delete(f"papers/{paper}/index")
    await build(c, paper)
    assert (await c.get(link)).status_code == 404
    assert (await c.get(url + "/messages")).json()["data"]["items"][-1]["sources"][0][
        "invalid"
    ]
    assert (await c.patch(url, json={"title": "A"})).is_success
    assert (await c.delete(url)).is_success
    assert (await c.get(url + "/messages")).status_code == 404
    report = (await c.get("ai/calls?action=rag_qa")).json()["data"]
    assert report["count"] == report["unknown"] == 1


@pytest.mark.parametrize("action", ["trash", "rebuild", "move", "expire"])
async def test_stale(
    client: httpx.AsyncClient, paper: int, action: str, provider: list
) -> None:
    c = client
    await build(c, paper)
    url = await session(c)
    f = (await c.post("folders", json={"name": "origin"})).json()["data"]["id"]
    move = {"action": "move", "ids": [paper], "folder_id": f}
    await c.post("papers/batch", json=move)
    body = confirm(await preview(c, url, {"folder": f}))
    if action == "move":
        await c.post("papers/batch", json={**move, "folder_id": None})
    if action == "rebuild":
        await c.delete(f"papers/{paper}/index")
        await build(c, paper)
    if action == "trash":
        await c.delete(f"papers/{paper}")
    if action == "expire":
        async with sessions.begin() as db:
            await db.execute(
                update(Message)
                .where(Message.ticket == body["ticket"])
                .values(expires=now() - timedelta(hours=1))
            )
    assert (await c.post(url + "/stream", json=body)).status_code == 409
    assert not (await c.get("ai/calls?action=rag_qa")).json()["data"]["count"]


@pytest.mark.parametrize("admin", [True, False])
async def test_private(
    client: httpx.AsyncClient, paper: int, account: dict, admin: bool
) -> None:
    c = client
    await build(c, paper)
    url = await session(c)
    data = await preview(c, url, {})
    assert (await c.post(url + "/stream", json=confirm(data))).status_code == 503
    await enter(
        c,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        admin,
    )
    assert (await c.get(url + "/messages")).status_code == 404
    assert (await c.get(f"chat/messages/{data['id']}/citations/1")).status_code == 404
    assert (
        await c.post(url + "/prepare", json={"question": "hello"})
    ).status_code == 404
    assert (await c.post(url + "/stream", json=confirm(data))).status_code == 404
    assert (await c.delete(url)).status_code == 404
    assert (await c.get("chat/sessions")).json()["data"]["items"] == []


@pytest.mark.parametrize("code", [401, 200, 206])
async def test_failure(
    client: httpx.AsyncClient, paper: int, provider: list, code: int
) -> None:
    async def respond(req: httpx.Request) -> httpx.Response:
        if code == 401:
            return httpx.Response(401)
        return reply(end=code == 206, reason="length" if code == 206 else "stop")

    provider.append(respond)
    await build(client, paper)
    url = await session(client)
    r = await client.post(url + "/stream", json=confirm(await preview(client, url, {})))
    assert r.status_code != 401
    m = (await client.get(url + "/messages")).json()["data"]["items"][-1]
    assert m["status"] == ("truncated" if code == 206 else "failed")
    if code != 401:
        assert m["content"] == "译文"


async def test_paper_ordinals() -> None:
    scope = Scope(ids=list(range(201, 401)))
    ctx = {"scope": {"ids": scope.ids}, "topic": "分析 F1"}
    for label, pos in [("十一", 11), ("21", 21), ("一百零五", 105), ("二百", 200)]:
        assert resolve(f"第{label}篇呢？", scope, ctx)[1].ids == [200 + pos]
    for label in ("一二", "九十十", "201", "0"):
        with pytest.raises(HTTPException) as error:
            resolve(f"第{label}篇呢？", scope, ctx)
        assert error.value.status_code == 422


async def test_rules() -> None:
    ctx = {"scope": {"ids": [81, 44]}, "topic": "分析 F1", "focus": 81}
    assert resolve("第二篇呢？", Scope(ids=[81, 44]), ctx) == (
        "分析 F1",
        Scope(ids=[44]),
        "分析 F1",
    )
    assert resolve("它用了什么方法", Scope(ids=[81, 44]), ctx)[1].ids == [81]
    assert resolve("F1", Scope(ids=[44]), ctx)[2] == ""
    assert validate("[1][2]", 2) is None
    for s in ("[10]", "[0]", "[99]", "[1,2]", "[1", "[01]", "[2]"):
        assert validate(s, 1)
    assert gap("F1", [], False)


@pytest.mark.parametrize("marker", ["1", "99", "0", "10"])
async def test_stream_citations(
    client: httpx.AsyncClient, paper: int, provider: list, marker: str
) -> None:
    from .test_ai import Bytes
    from .test_library import pdf, send

    other = (await send(client, pdf("other"))).json()["data"]["id"]
    await build(client, paper)
    await build(client, other)
    url = await session(client)
    data = await preview(client, url, {"ids": [paper, other]})
    assert len(data["sources"]) == 2
    chosen = data["sources"][1]
    sent = []

    async def respond(req: httpx.Request) -> httpx.Response:
        sent.append(json.loads(json.loads(req.content)["messages"][1]["content"]))
        body = ""
        for text in ["离线[", marker, "]"]:
            body += (
                "data: "
                + json.dumps(
                    {"choices": [{"delta": {"content": text}}]}, ensure_ascii=False
                )
                + "\n\n"
            )
        body += 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(
            200, stream=Bytes(body), headers={"content-type": "text/event-stream"}
        )

    provider.append(respond)
    r = await client.post(
        url + "/stream", json={**confirm(data), "ids": [chosen["chunk_id"]]}
    )
    assert "event: done" in r.text
    assert len(sent[0]["证据"]) == 1
    assert sent[0]["证据"][0]["来源"] == [paper, other].index(chosen["paper_id"]) + 1
    last = (await client.get(url + "/messages")).json()["data"]["items"][-1]
    assert last["content"] == "离线[" + marker + "]"
    assert (last["warning"] is None) == (marker == "1")
    assert (
        last["sources"][0]["citation"] == 1
        and last["sources"][0]["chunk_id"] == chosen["chunk_id"]
    )
