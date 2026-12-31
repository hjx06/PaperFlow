# ruff: noqa: F811
import asyncio
import json
from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pymupdf
import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select, update

from app.ai.deepseek import ModelError
from app.core.config import settings
from app.db.session import sessions
from app.main import app
from app.models.comparison import Member, Run
from app.models.library import Paper
from app.repositories.ai import now
from app.services.comparison import offer, restrict, validate
from app.services.metrics import audit, pairs, records, scalar

from .test_accounts import enter, pytestmark  # noqa:F401
from .test_ai import Bytes, provider  # noqa:F401
from .test_library import pdf, send
from .test_retrieval import build, paper  # noqa:F401


def plan(ids: list[int]) -> dict:
    return {
        "members": [{"paper_id": i} for i in ids],
        "dimensions": ["methods", "results"],
    }


@pytest.fixture
async def two(client: httpx.AsyncClient, paper: int) -> tuple[list[int], str]:
    ids = []
    for name in "ab":
        with pymupdf.open() as doc:
            doc.new_page().insert_text(
                (40, 60), f"Methods: classification using model {name}"
            )
            doc.new_page().insert_text((40, 60), "Results: excluded-marker")
            ids.append((await send(client, doc.tobytes())).json()["data"]["id"])
    for i in ids:
        await build(client, i)
    res = await client.post("comparisons", json=plan(ids))
    assert res.status_code == 200
    return ids, "comparisons/" + str(res.json()["data"])


@pytest.mark.parametrize("size", [1, 2, 3, 4, 5, 0])
async def test_size(client: httpx.AsyncClient, paper: int, size: int) -> None:
    ids = [paper] if size else []
    for i in range(1, size):
        ids.append((await send(client, pdf(str(i)))).json()["data"]["id"])
    for i in ids:
        await build(client, i)
    assert (await client.post("comparisons", json=plan(ids))).status_code == (
        200 if 2 <= size <= 4 else 422
    )


async def ticket(c: httpx.AsyncClient, path: str) -> dict:
    t = (await c.post(path + "/prepare")).json()["data"]
    return {"ticket": t["ticket"], "confirmed": True, "keys": ["A1", "B1"]}


async def test_local(client: httpx.AsyncClient, two: tuple) -> None:
    c = client
    ids, path = two
    assert (await c.post("comparisons", json=plan(ids * 2))).status_code == 422
    assert (
        await c.post("comparisons", json=plan([ids[0], 99999999]))
    ).status_code == 404
    payload = plan(ids)
    payload["members"][0]["review_id"] = 99999999
    assert (await c.post("comparisons", json=payload)).status_code == 409
    assert (await c.get(path + "/citations/C1")).status_code == 404
    for i, k in enumerate("AB"):
        assert (await c.get(path + "/citations/" + k + "1")).json()["data"][
            "paper_id"
        ] == ids[i]
    assert (
        await c.post(path + "/stream", json=await ticket(c, path))
    ).status_code == 503
    assert (await c.patch(path, json={"title": "试验"})).is_success
    assert (await c.get(path)).json()["data"]["title"] == "试验"
    assert (await c.post(path + "/refresh")).is_success
    assert (await c.get("ai/calls")).json()["data"]["count"] == 0
    assert (await c.delete(path)).is_success
    assert (await c.get(path)).status_code == 404


async def test_lifecycle(client: httpx.AsyncClient, two: tuple) -> None:
    c = client
    ids, path = two
    pid = f"papers/{ids[0]}"
    data = await ticket(c, path)
    await c.delete(pid)
    col = (await c.get(path)).json()["data"]["columns"]
    assert col[0]["stale"] and not col[0]["sources"] and col[1]["sources"]
    assert (await c.get(path + "/citations/A1")).status_code == 409
    await c.post(pid + "/restore")
    assert (await c.get(path + "/citations/A1")).is_success
    # 无本地模型时重建失败应保留可读旧版本，显式移除再建才是新版本。
    previous = col[0]["version"]
    assert (await build(c, ids[0], True))["status"] == "failed"
    assert (await c.get(path + "/citations/A1")).is_success
    catalog = (await c.get("comparisons/catalog")).json()["data"]
    assert next(b for b in catalog if b["id"] == ids[0])["version"] == previous
    assert (await c.delete(pid + "/index")).is_success
    rebuilt = await build(c, ids[0], True)
    assert rebuilt["status"] == "keyword" and rebuilt["id"] != previous
    assert (await c.post(path + "/stream", json=data)).status_code == 409
    assert (await c.get(path + "/citations/A1")).status_code == 409
    async with sessions.begin() as db:
        await db.execute(delete(Paper).where(Paper.id == ids[0]))
        assert not await db.scalar(select(Member).where(Member.paper_id == ids[0]))
    assert (await c.get(path + "/citations/B1")).is_success
    assert (await c.post(path + "/refresh")).status_code == 409


@pytest.mark.parametrize("admin", [True, False])
async def test_foreign(
    client: httpx.AsyncClient, two: tuple, account: dict, admin: bool
) -> None:
    c = client
    ids, path = two
    await enter(
        c,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        admin,
    )
    other = (await send(c, pdf("a"))).json()["data"]["id"]
    await build(c, other)
    assert (await c.post("comparisons", json=plan([other, ids[0]]))).status_code == 404
    for url in (path, path + "/citations/A1"):
        assert (await c.get(url)).status_code == 404
    assert (await c.delete(path)).status_code == 404
    assert (await c.post(path + "/prepare")).status_code == 404


def answer(keys: list[str]) -> dict:
    return {
        "schema_version": 1,
        "questions": [],
        "findings": [
            {
                "dimension": "methods",
                "kind": "差异",
                "parts": [
                    {"member": s, "text": "离线验证", "refs": [k]}
                    for s, k in zip("AB", keys, strict=False)
                ],
            }
        ],
    }


@pytest.mark.parametrize("case", ["ok", "invalid", "timeout", "limited", "truncated"])
async def test_stream(
    client: httpx.AsyncClient, two: tuple, provider: list, case: str
) -> None:
    calls = []
    c = client
    _, path = two

    async def respond(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if case == "timeout":
            raise httpx.ReadTimeout("test")
        if case == "limited":
            return httpx.Response(429)
        raw = json.dumps(answer(["A1", "B1"])) if case != "invalid" else "error"
        obj = {
            "choices": [
                {
                    "delta": {"content": raw},
                    "finish_reason": "length" if case == "truncated" else "stop",
                }
            ]
        }
        return httpx.Response(
            200,
            stream=Bytes("data: " + json.dumps(obj) + "\n\ndata: [DONE]\n\n"),
            headers={"content-type": "text/event-stream"},
        )

    provider.append(respond)
    t = await ticket(c, path)
    await c.request("DELETE", path + "/prepare", json={"ticket": t["ticket"]})
    assert (await c.post(path + "/stream", json=t)).status_code == 409
    t = await ticket(c, path)
    async with sessions.begin() as db:
        await db.execute(
            update(Run)
            .where(Run.ticket == t["ticket"])
            .values(expires=now() - timedelta(minutes=1))
        )
    assert (await c.post(path + "/stream", json=t)).status_code == 409
    t = await ticket(c, path)
    assert (
        await c.post(path + "/stream", json={**t, "keys": ["A1", "A1"]})
    ).status_code == 422
    assert not calls
    responses = await asyncio.gather(
        *(c.post(path + "/stream", json=t) for _ in range(2))
    )
    assert len(calls) == 1
    assert (
        b"excluded-marker" not in calls[0].content
        and b"classification" in calls[0].content
    )
    assert sorted(r.status_code for r in responses) == sorted(
        [409, {"limited": 429, "timeout": 504}.get(case, 200)]
    )
    log = (await c.get("ai/calls?action=paper_compare")).json()["data"]
    assert log["count"] == log["unknown"] == 1
    d = (await c.get(path)).json()["data"]
    assert (
        bool(d["analysis"]) == (case == "ok")
        and d["state"] != "running"
        and len(d["columns"]) == 2
    )


async def test_stop(client: httpx.AsyncClient, two: tuple, provider: list) -> None:
    closed = asyncio.Event()
    signal = asyncio.Event()

    class Waiting(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'data: {"choices":[{"delta":{"content":"part"}}]}\n\n'
            await asyncio.sleep(10)

        async def aclose(self) -> None:
            closed.set()

    async def respond(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, stream=Waiting(), headers={"Content-Type": "text/event-stream"}
        )

    provider.append(respond)
    path = two[1]
    req = client.build_request(
        "POST", path + "/stream", json=await ticket(client, path)
    )
    first = True

    async def receive() -> dict:
        nonlocal first
        if first:
            first = False
            return {"type": "http.request", "body": req.content}
        await signal.wait()
        return {"type": "http.disconnect"}

    async def sender(message: dict) -> None:
        if b"event: meta" in message.get("body", b""):
            signal.set()

    await asyncio.wait_for(
        app(
            {
                "type": "http",
                "method": "POST",
                "scheme": "http",
                "path": req.url.path,
                "headers": [(k.lower(), v) for k, v in req.headers.raw],
                "query_string": b"",
                "server": ("test", 80),
                "http_version": "1.1",
            },
            receive,
            sender,
        ),
        5,
    )
    assert closed.is_set()
    assert (await client.get(path)).json()["data"]["state"] == "stopped"


@pytest.mark.parametrize("keys", [["B1", "A1"], ["A1", "B2"], ["A1"], []])
async def test_bad_cites(keys: list) -> None:
    with pytest.raises(ModelError):
        validate(json.dumps(answer(keys)), ["A1", "B1"], ["methods"])


async def test_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "compare_budget", 1000)
    cols = [
        {
            "letter": letter,
            "title": "同名",
            "stale": False,
            "cells": {"methods": []},
            "rows": [],
            "sources": {
                letter + "1": {"text": "hidden", "group": "方法"},
                letter + "2": {"text": "x" * 501, "group": "方法"},
            },
        }
        for letter in "AB"
    ]
    data = offer(cols, ["methods"], "")
    assert "A2" not in str(data)
    with pytest.raises(HTTPException):
        restrict(data, ["A1"])
    for c in cols:
        c["sources"][c["letter"] + "1"]["text"] = "x" * 501
    with pytest.raises(HTTPException):
        offer(cols, ["methods"], "")


@pytest.mark.parametrize(
    "value",
    ["55.0/70.9", "-3±2", "<10", "≥3", "87 (95% CI)", "4.0-5.0", "1,23", "NaN", "1e4"],
)
async def test_ranges(value: str) -> None:
    assert not scalar(value, "%")[0]


async def test_precision() -> None:
    assert scalar("−1,021.05%", "") == ("-1021.05", "%")
    line = "Dataset: X; Edition:v1; Task:tag; Method:m; Split:test S; Protocol:P; Metric:Macro-F1; Definition: harmonic; Average:macro; Setting:fixed; Statistic: single; Direction:higher; Value: "
    a, b = (
        {**records(line + v, k)[0], "id": k}
        for k, v in (("A1", "84.01%"), ("B1", "87.12%"))
    )
    assert pairs([a, b])[0]["delta"] == "3.11"
    for field, v in [
        ("average", "micro"),
        ("metric", "Micro-F1"),
        ("split", "validation S"),
        ("metric", "Top-1"),
        ("metric", "Top-5"),
        ("pending", True),
        ("normalized_unit", ""),
    ]:
        assert "delta" not in pairs([a, {**b, field: v}])[0]
    assert not records("Dataset: X; Metric: Accuracy", "A1")
    assert audit(
        {
            "dataset": "X",
            "method": "m",
            "setting": "test",
            "value": "87",
            "unit": "%",
            "metric": "F1",
        },
        {1: "X test m F1", 2: "87%"},
    )["pending"]


async def test_review_version(
    client: httpx.AsyncClient, two: tuple, provider: list
) -> None:
    from .test_review import prep, response

    async def respond(req: httpx.Request) -> httpx.Response:
        return response("ok")

    provider.append(respond)
    ids, _ = two
    key, body = await prep(client, ids[0])
    assert (await client.post(f"papers/{ids[0]}/reviews/stream", json=body)).is_success
    payload = plan(ids)
    payload["members"][0]["review_id"] = key
    res = await client.post("comparisons", json=payload)
    assert res.is_success
    path = "comparisons/" + str(res.json()["data"])
    assert (await client.get(path + "/citations/A1")).is_success
    payload["members"][1]["review_id"] = key
    assert (await client.post("comparisons", json=payload)).status_code == 409
    assert (await client.delete(f"reviews/{key}")).is_success
    assert (await client.get(path + "/citations/A1")).status_code == 409
    assert (await client.get(path + "/citations/B1")).is_success
    assert not (await client.get(path)).json()["data"]["columns"][0]["sources"]


@pytest.mark.parametrize("text", ["得分999", "可直接比较", "提高3个百分点", "排名第一"])
async def test_unsupported(text: str) -> None:
    a = answer(["A1", "B1"])
    a["findings"][0]["parts"][0]["text"] = text
    with pytest.raises(ModelError):
        validate(json.dumps(a), ["A1", "B1"], ["methods"])


async def test_multiline_and_units() -> None:
    line = "数据集：新闻; 方法：编码器; 设置：固定; 指标：准确率; 数值："
    result = records(line + "87%\n" + line + "84%", "A3")
    assert [r["number"] for r in result] == ["87", "84"]
    assert all(r["normalized_unit"] == "%" for r in result)
    row = {
        "method": "Encoder",
        "dataset": "Corpus",
        "setting": "test",
        "metric": "F1",
        "unit": "%",
        "value": "87%",
    }
    assert audit(row, {1: "Corpus test Encoder F1 - 87%"})["pending"]
    assert audit(row, {1: "Corpus test Encoder F1 87%"})["normalized_unit"] == "%"
    assert audit(row, {1: "Corpus test Encoder F1", 2: "87%"})["pending"]


async def test_duplicate_experiments() -> None:
    from types import SimpleNamespace

    from app.services.comparison import cells

    line = "Dataset:X; Method:A; Metric:F1; Setting:S; Value:"
    items = {
        k: SimpleNamespace(text=line + v) for k, v in (("A1", "84%"), ("A2", "89%"))
    }
    _, rows = cells("A", ["metrics"], items, None, dict.fromkeys(items, "实验"))
    assert len(rows) == 2 and all(r["pending"] for r in rows)
