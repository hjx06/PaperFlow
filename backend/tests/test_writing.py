# ruff: noqa: F811
import asyncio
import json
from collections.abc import AsyncIterator
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from docx import Document
from openpyxl import load_workbook

from app.main import app
from app.services.synthesis import compose, risk

from .test_accounts import enter, pytestmark  # noqa:F401
from .test_ai import Bytes, provider  # noqa:F401
from .test_comparison import two  # noqa:F401
from .test_retrieval import paper  # noqa:F401


@pytest.fixture
async def ready(client: httpx.AsyncClient, two: tuple) -> tuple:
    ids, path = two
    b = {
        "kind": "comparison",
        "parent": int(path.split("/")[-1]),
        "codes": ["A1", "A2", "B1"],
    }

    async def post() -> dict:
        return (await client.post("notes/capture", json=b)).json()["data"]

    a = await post()
    assert (await post())["duplicate"]
    note = (await client.get("notes/" + str(a["id"]))).json()["data"]["note"]
    doc = {
        "title": "文献测试",
        "notes": [a["id"]],
        "refs": note["refs"],
        "multi": True,
        "sections": [
            {
                "id": uuid4().hex,
                "title": "方法",
                "paragraphs": [
                    {"id": uuid4().hex, "text": "中文", "refs": note["refs"]}
                ],
            }
        ],
    }
    key = (await client.post("syntheses", json=doc)).json()["data"]
    return path, "notes/" + str(a["id"]), "syntheses/" + str(key), note, doc


async def test_notes(client: httpx.AsyncClient, ready: tuple) -> None:
    c = client
    path, n, d, note, doc = ready
    b = {k: note[k] for k in ["title", "refs", "revision"]}
    b.update(body="=1+2", tags=["专题"])
    assert (await c.put(n, json=b)).is_success
    assert (await c.put(n, json=b)).status_code == 409
    assert (await c.get("notes?tag=专题&kind=comparison")).json()["data"]["items"]
    for deleted in [True, False]:
        b.update(deleted=deleted, revision=b["revision"] + 1)
        assert (await c.put(n, json=b)).is_success
        assert (
            await c.get("notes/bundle?ids=" + str(note["id"]))
        ).is_success != deleted
    res = await c.get("notes/export?fmt=xlsx&ids=" + str(note["id"]))
    wb = load_workbook(BytesIO(res.content))
    assert wb.worksheets[0]["C2"].data_type == "s"
    assert Document(BytesIO((await c.get(d + "/export?fmt=docx")).content)).tables
    assert (await c.get(path + "/export")).is_success
    assert (await c.put(d, json={**doc, "revision": 1, "title": "修改"})).is_success
    assert (await c.post(d + "/restore?v=1&revision=2")).is_success
    assert (await c.get(d)).json()["data"]["doc"]["title"] == doc["title"]
    assert (await c.delete(path)).is_success
    assert not (await c.get(n)).json()["data"]["sources"]
    assert "中文" not in (await c.get(d + "/export?fmt=md")).text
    assert (await c.post(d + "/prepare", json={"revision": 3})).status_code == 409


async def test_owner(client: httpx.AsyncClient, ready: tuple, account: dict) -> None:
    path, n, d, note, doc = ready
    c = client
    await enter(
        c,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        True,
    )
    for url in (
        n,
        d,
        d + "/export?fmt=docx",
        "research-sources/" + note["refs"][0],
        path + "/export",
    ):
        assert (await c.get(url)).status_code == 404
    assert (await c.post("syntheses", json=doc)).status_code == 409


async def test_no_key(client: httpx.AsyncClient, ready: tuple) -> None:
    _, _, d, note, _ = ready
    data = (await client.post(d + "/prepare", json={"revision": 1})).json()["data"]
    body = {"ticket": data["ticket"], "confirmed": True, "keys": note["refs"]}
    assert (await client.post(d + "/stream", json=body)).status_code == 503
    assert (await client.delete(d + "/prepare?ticket=" + data["ticket"])).is_success
    assert (await client.post(d + "/stream", json=body)).status_code == 409


def result() -> dict:
    return {
        "schema_version": 1,
        "sections": [
            {
                "index": 1,
                "paragraphs": [
                    {"text": "离线验证", "kind": "综合推断", "refs": [1, 2]}
                ],
                "gaps": [],
            }
        ],
    }


@pytest.mark.parametrize("case", ["ok", "bad", "cite", "length", "timeout"])
async def test_generation(
    client: httpx.AsyncClient, ready: tuple, provider: list, case: str
) -> None:
    _, _, d, note, _ = ready
    calls = []

    async def respond(req: httpx.Request) -> httpx.Response:
        calls.append(req.content)
        if case == "timeout":
            raise httpx.ReadTimeout("test")
        obj = result()
        if case == "cite":
            obj["sections"][0]["paragraphs"][0]["refs"] = [1, 3]
        packet = {
            "choices": [
                {
                    "delta": {"content": "{" if case == "bad" else json.dumps(obj)},
                    "finish_reason": "length" if case == "length" else "stop",
                }
            ]
        }
        return httpx.Response(
            200,
            stream=Bytes("data: " + json.dumps(packet) + "\n\ndata: [DONE]\n\n"),
            headers={"content-type": "text/event-stream"},
        )

    provider.append(respond)
    data = (await client.post(d + "/prepare", json={"revision": 1})).json()["data"]
    body = {"ticket": data["ticket"], "confirmed": True, "keys": note["refs"][::2]}
    assert not calls
    res = await asyncio.gather(
        *(client.post(d + "/stream", json=body) for _ in range(2))
    )
    assert 409 in [r.status_code for r in res]
    assert len(calls) == 1 and b"excluded-marker" not in calls[0]
    view = (await client.get(d)).json()["data"]
    assert view["current"] == 1 and len(view["versions"]) == (2 if case == "ok" else 1)
    if case == "ok":
        assert (await client.post(d + "/restore?v=-1&revision=1")).is_success
    log = (await client.get("ai/calls?action=synthesis")).json()["data"]
    assert log["count"] == log["unknown"] == 1


async def test_attribution() -> None:
    assert risk("DPR 的命中率指段落中包含答案的比例")
    assert risk("ICT 的预训练成本是 DPR 的局限")
    assert not risk("前 k 段中至少一段含答案的问题占全部问题的比例")
    assert risk("实验提高 3 个百分点")
    with pytest.raises(ValueError):
        compose(
            json.dumps(result()), {"sections": [{"id": "a"}]}, None, ["a", "b"], [1, 1]
        )


async def test_stop(client: httpx.AsyncClient, ready: tuple, provider: list) -> None:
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
    path = ready[2]
    data = (await client.post(path + "/prepare", json={"revision": 1})).json()["data"]
    req = client.build_request(
        "POST",
        path + "/stream",
        json={"ticket": data["ticket"], "keys": ready[3]["refs"], "confirmed": True},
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


async def test_scope_and_rollback(client: httpx.AsyncClient, ready: tuple) -> None:
    _, n, d, note, doc = ready
    data = (await client.post(d + "/prepare", json={"revision": 1})).json()["data"]
    body = {"ticket": data["ticket"], "keys": note["refs"], "confirmed": True}
    assert (await client.put(d, json={**doc, "revision": 1})).is_success
    assert (await client.post(d + "/stream", json=body)).status_code == 409
    assert (
        await client.post("notes", json={"title": "fake", "refs": ["a" * 32]})
    ).status_code == 409
    assert (
        await client.put(
            n, json={"title": "a", "refs": note["refs"][0:1], "revision": 1}
        )
    ).is_success
    assert (
        await client.put(n, json={"title": "a", "refs": note["refs"], "revision": 2})
    ).is_success
    assert (await client.get(n)).json()["data"]["note"]["edited"]


async def test_personal_opt_in() -> None:
    from fastapi import HTTPException

    from app.schemas.writing import Send
    from app.services.synthesis import select_material

    src = [
        {
            "key": k * 32,
            "paper_id": 1,
            "title": "文献",
            "authors": None,
            "year": None,
            "page": 1,
            "text": k,
        }
        for k in "ab"
    ]
    data = {
        "items": src,
        "personal": [{"id": 1, "refs": [], "body": "个人想法"}],
        "budget": 1000,
        "title": "文章",
        "question": "",
        "language": "中文",
        "target": 500,
        "outline": ["方法"],
    }
    b = Send(ticket="a" * 32, keys=["a" * 32], confirmed=True)
    assert "个人想法" not in select_material(data, b)[0]
    b.private = [1]
    with pytest.raises(HTTPException):
        select_material(data, b)
    b.keys.append("b" * 32)
    assert "个人想法" in select_material(data, b)[0]


async def test_chapter_scope(
    client: httpx.AsyncClient, ready: tuple, provider: list
) -> None:
    _, _, d, note, _ = ready
    doc = (await client.get(d)).json()["data"]["doc"]
    saved = doc["sections"][0]
    s = {
        "id": uuid4().hex,
        "title": "机制",
        "task": "改变了什么",
        "target": 320,
        "notes": doc["notes"],
        "paragraphs": [],
    }
    doc["sections"].append(s)
    assert (await client.put(d, json=doc)).is_success
    data = (
        await client.post(d + "/prepare", json={"revision": 2, "section": s["id"]})
    ).json()["data"]
    assert data["target"] == 320
    seen = []

    async def response(req: httpx.Request) -> httpx.Response:
        payload = json.loads(req.content)["messages"]
        obj = json.loads(payload[1]["content"])
        seen.append(obj)
        item = result()
        item["sections"][0]["paragraphs"][0].update(kind="分析推断", refs=[1])
        packet = {
            "choices": [
                {"delta": {"content": json.dumps(item)}, "finish_reason": "stop"}
            ]
        }
        return httpx.Response(
            200,
            stream=Bytes("data: " + json.dumps(packet) + "\n\ndata: [DONE]\n\n"),
            headers={"content-type": "text/event-stream"},
        )

    provider.append(response)
    await client.post(
        d + "/stream",
        json={"ticket": data["ticket"], "keys": note["refs"][:1], "confirmed": True},
    )
    assert seen[0]["mode"] == "单篇研读" and seen[0]["paper_groups"] == [[1]]
    assert seen[0]["outline"][0]["refs"] == [1] and "excluded-marker" not in str(seen)
    assert "中文" not in seen[0]["neighbors"].values()
    from app.schemas.writing import Answer

    contract = Answer.model_validate(seen[0]["output_contract"])
    assert contract.sections[0].paragraphs[0].kind == "作者陈述"
    view = (await client.get(d + "?v=-1")).json()["data"]["doc"]
    assert view["sections"][0] == saved
    assert view["sections"][1]["paragraphs"][0]["text"] == "离线验证"


async def test_scope_expiry(
    client: httpx.AsyncClient, ready: tuple, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from app.services import synthesis

    _, _, d, note, _ = ready
    data = (await client.post(d + "/prepare", json={"revision": 1})).json()["data"]
    later = synthesis.now() + timedelta(minutes=11)
    monkeypatch.setattr(synthesis, "now", lambda: later)
    assert (
        await client.post(
            d + "/stream",
            json={"ticket": data["ticket"], "keys": note["refs"], "confirmed": True},
        )
    ).status_code == 409


async def test_plan_and_language() -> None:
    from app.services.review_plan import body_length, instructions, plan

    assert all(
        w not in instructions(True)
        for w in ("DPR", "FiD", "ICT", "65.2", "http", "SKILL")
    )
    assert body_length("A well-known test.", "English") == 3
    assert body_length("范围 甲。", "中文") == 4
    assert "样本集合" in risk("二者分母与事件均不同。")
    assert "样本集合" in risk("分母相同但判定对象不同。")
    assert not risk("无法判断分母是否一致。")
    assert risk("65.2% 到 41.5% 的转化率") and risk("证明仅靠阅读")
    rows = plan(
        {
            "sections": [
                {"title": "甲", "notes": [1], "paragraphs": []},
                {"title": "乙", "paragraphs": []},
            ],
            "refs": ["z"],
            "target": 500,
        },
        {1: ["z"]},
    )
    assert (
        rows[0]["target"] > rows[1]["target"] and sum(r["target"] for r in rows) == 500
    )


async def test_renumber_and_text() -> None:
    from app.schemas.writing import Send
    from app.services.outputs import content
    from app.services.synthesis import select_material

    keys = [c * 32 for c in "abc"]
    items = [
        {
            "title": "同名",
            "authors": "",
            "year": "",
            "page": 2,
            "key": k,
            "paper_id": p,
            "text": t,
        }
        for k, p, t in zip(keys, [2, 2, 1], ["排除词", "甲", "乙"], strict=True)
    ]
    obj, _ = select_material(
        {
            "items": items,
            "personal": [],
            "target": 500,
            "title": "标题",
            "question": "",
            "language": "中文",
            "budget": 1000,
            "outline": [{"title": "比较", "task": "", "target": 500, "keys": keys}],
        },
        Send(ticket=keys[0], keys=keys[1:], confirmed=True),
    )
    assert "排除词" not in obj and json.loads(obj)["outline"][0]["refs"] == [1, 2]
    assert json.loads(obj)["paper_groups"] == [[1], [2]]
    text = "作者陈述 · 这是手写文字"
    assert text in str(
        content(
            {
                "doc": {
                    "title": "稿",
                    "sections": [
                        {
                            "title": "章",
                            "paragraphs": [
                                {"text": text, "refs": [], "status": "个人观点"}
                            ],
                        }
                    ],
                },
                "sources": {},
            }
        )
    )


async def test_caption_definition_and_scope() -> None:
    from fastapi import HTTPException

    from app.schemas.writing import Send
    from app.services.review_plan import evidence_map
    from app.services.synthesis import select_material

    a, b = "a" * 32, "b" * 32
    sources = [
        {"text": "Table 2: percentage of retrieved passages"},
        {"text": "The fraction of ques-\ntions that match."},
    ]
    result_map = evidence_map(sources, [[1, 2]])[0]
    assert result_map["captions_only"] == [1]
    assert result_map["definitions"] == [
        {"number": 2, "definition": "The fraction of questions that match."}
    ]
    items = [
        {
            "title": "x",
            "year": None,
            "authors": "",
            "paper_id": 1,
            "page": 1,
            "key": k,
            "text": s["text"],
        }
        for k, s in zip([a, b], sources, strict=True)
    ]
    data = {
        "title": "",
        "question": "",
        "target": 200,
        "language": "中文",
        "items": items,
        "outline": ["test"],
        "budget": 1200,
        "personal": [],
        "section": a,
        "previous": [{"id": b, "text": "前文要点"}],
    }
    send = Send(ticket=a, confirmed=True, keys=[b])
    prompt = select_material(data, send)[0]
    assert "前文要点" not in prompt and "Table" not in prompt
    send.previous = [b]
    with pytest.raises(HTTPException):
        select_material(data, send)
    send.keys = [a, b]
    assert "前文要点" in select_material(data, send)[0]


@pytest.mark.parametrize(
    ("refs", "msg"), [([0], "greater"), ([1, 1], "重复引用"), ([3], "超出本次材料")]
)
async def test_diagnostics(refs: list[int], msg: str) -> None:
    r = result()
    r["sections"][0]["paragraphs"][0]["refs"] = refs
    with pytest.raises(ValueError, match=msg):
        compose(json.dumps(r), {"sections": [{"id": "a"}]}, None, ["a", "b"], [1, 2])


async def test_strict_outer_json() -> None:
    from app.ai.deepseek import ModelError
    from app.services.synthesis import parse_answer

    raw = json.dumps(result())
    fence = chr(96) * 3
    assert parse_answer(fence + "json\n" + raw + "\n" + fence) == parse_answer(raw)
    for invalid in [raw + raw, "说明" + raw, raw[:-1], '{"sections":[],"sections":[]}']:
        with pytest.raises(ModelError):
            parse_answer(invalid)
