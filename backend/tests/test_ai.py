import asyncio
import json
from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from pydantic import SecretStr

from app.ai.deepseek import DeepSeek
from app.core.config import settings
from app.main import app

from .test_accounts import enter, pytestmark  # noqa: F401
from .test_reader import upload


@pytest.fixture
async def path(client: httpx.AsyncClient, account: dict) -> str:
    await enter(client, account)
    return await upload(client)


base = {"page": 1, "quote": "隐私选段", "action": "translate", "confirmed": True}
suffix = "/ai/stream"


class Bytes(httpx.AsyncByteStream):
    def __init__(self, body: str):
        self.body = body

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for n in self.body.encode():
            yield bytes([n])


def reply(reason: str = "stop", end: bool = True, usage: bool = True) -> httpx.Response:
    body = ': heartbeat\r\n\r\ndata: \r\n\r\ndata: {"model":"deepseek-flash","choices":[{"delta":{"content":"译文","reasoning_content":"隐藏"}}]}\r\n\r\n'
    body += 'data: {"choices":[{"delta":{},"finish_reason":"' + reason + '"}]}\n\n'
    if usage:
        body += 'data: {"choices":[],"usage":{"prompt_tokens":6,"completion_tokens":4,"total_tokens":10,"prompt_cache_hit_tokens":2}}\n\n'
    if end:
        body += "data: [DONE]\n\n"
    return httpx.Response(
        200, stream=Bytes(body), headers={"content-type": "text/event-stream"}
    )


@pytest.fixture
async def provider(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[list[Callable]]:
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("offline-fixture"))
    monkeypatch.setattr(settings, "llm_model", "deepseek-flash")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.deepseek.com/v1/")
    handlers: list[Callable] = []

    async def respond(req: httpx.Request) -> httpx.Response:
        return await handlers[0](req)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as upstream:
        monkeypatch.setattr(app.state, "llm", DeepSeek(upstream), raising=False)
        yield handlers


@pytest.mark.parametrize("task", ["translate", "explain", "summarize", "ask"])
async def test_selection(
    client: httpx.AsyncClient,
    path: str,
    provider: list,
    task: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    data = {**base, "action": task}
    if task == "ask":
        data["question"] = "隐私问题"

    async def respond(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v1/chat/completions"
        obj = json.loads(req.content)
        assert (
            obj["thinking"]["type"] == "disabled"
            and obj["stream_options"]["include_usage"]
        )
        assert json.loads(obj["messages"][1]["content"]) == (
            {"选段": "隐私选段", "问题": "隐私问题"}
            if task == "ask"
            else {"选段": "隐私选段"}
        )
        return reply()

    provider.append(respond)
    r = await client.post(path + suffix, json=data)
    assert (
        r.status_code == 200
        and "译文" in r.text
        and "隐藏" not in r.text
        and "event: done" in r.text
    )
    logs = await client.get("ai/calls")
    row = logs.json()["data"]["rows"][0]
    assert (
        row["request_id"] == r.headers["x-request-id"] and row["first_ms"] is not None
    )
    assert row["total_tokens"] == 10 and row["status"] == "completed"
    for value in ["隐私选段", "隐私问题", "译文", "offline-fixture"]:
        assert value not in logs.text + caplog.text


async def test_validation(
    client: httpx.AsyncClient,
    path: str,
    provider: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for bad in [
        {"page": 3},
        {"quote": " "},
        {"quote": "字" * 6001},
        {"confirmed": False},
        {"action": "ask"},
        {"question": "a", "action": "bad"},
        {"question": "a" * 501, "action": "ask"},
        {"model": "x"},
    ]:
        assert (
            await client.post(path + suffix, json={**base, **bad})
        ).status_code == 422
    monkeypatch.setattr(settings, "llm_api_key", SecretStr(""))
    assert not (await client.get("ai/status")).json()["data"]["configured"]
    assert (await client.post(path + suffix, json=base)).status_code == 503
    assert not (await client.get("ai/calls")).json()["data"]["count"]


@pytest.mark.parametrize(
    "case,code,status",
    [
        (401, 502, "failed"),
        (403, 502, "failed"),
        (402, 503, "failed"),
        (429, 429, "failed"),
        (500, 503, "failed"),
        ("timeout", 504, "failed"),
        ("cut", 200, "failed"),
        ("length", 200, "truncated"),
        ("absent", 200, "completed"),
    ],
)
async def test_failure(
    client: httpx.AsyncClient,
    path: str,
    provider: list,
    case: int | str,
    code: int,
    status: str,
) -> None:
    async def respond(req: httpx.Request) -> httpx.Response:
        if isinstance(case, int):
            return httpx.Response(case, text="sensitive")
        if case == "timeout":
            raise httpx.ReadTimeout("sensitive")
        return reply("length" if case == "length" else "stop", case != "cut", False)

    provider.append(respond)
    r = await client.post(path + suffix, json=base)
    assert r.status_code == code and "sensitive" not in r.text
    if case == "cut":
        assert "event: error" in r.text and "event: done" not in r.text
    report = (await client.get("ai/calls")).json()["data"]
    assert (
        report["rows"][0]["status"] == status
        and report["unknown"] == 1
        and report["tokens"] is None
    )


async def test_controls(
    client: httpx.AsyncClient,
    path: str,
    account: dict,
    provider: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = asyncio.Event()
    proceed = asyncio.Event()

    async def respond(req: httpx.Request) -> httpx.Response:
        started.set()
        await proceed.wait()
        return reply()

    provider.append(respond)
    monkeypatch.setattr(settings, "llm_per_minute", 2)
    task = asyncio.create_task(client.post(path + suffix, json=base))
    await asyncio.wait_for(started.wait(), 5)
    assert (await client.post(path + suffix, json=base)).status_code == 429
    proceed.set()
    assert (await task).status_code == 200
    assert (
        await client.post(
            path + suffix,
            json={
                **base,
                "action": "ask",
                "quote": "字" * 6000,
                "question": "问" * 500,
            },
        )
    ).status_code == 200
    assert (await client.post(path + suffix, json=base)).status_code == 429
    assert (await client.get("ai/calls")).json()["data"]["successes"] == 2
    assert (await client.get("admin/ai/calls")).status_code == 403
    await enter(
        client,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        True,
    )
    assert (await client.post(path + suffix, json=base)).status_code == 404
    assert (await client.get("ai/calls")).json()["data"]["count"] == 0
    report = (
        await client.get(
            "admin/ai/calls?action=ask&model=deepseek-flash&status=completed&size=1"
        )
    ).json()["data"]
    assert (
        report["count"] >= 1
        and report["successes"] == report["count"]
        and len(report["rows"]) == 1
    )


async def test_trash(client: httpx.AsyncClient, path: str, provider: list) -> None:
    await client.delete(path)
    assert (await client.post(path + suffix, json=base)).status_code == 404
    client.headers.pop("Authorization")
    assert (await client.post(path + suffix, json=base)).status_code == 401


async def test_generate(provider: list) -> None:
    async def respond(req: httpx.Request) -> httpx.Response:
        assert not json.loads(req.content)["stream"]
        return httpx.Response(
            200,
            json={
                "model": "deepseek-flash",
                "choices": [{"message": {"content": "结果"}, "finish_reason": "stop"}],
            },
        )

    provider.append(respond)
    assert (await app.state.llm.generate("示例")).text == "结果"


async def test_deadline(
    client: httpx.AsyncClient,
    path: str,
    provider: list,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_timeout", 1)

    async def respond(req: httpx.Request) -> httpx.Response:
        await asyncio.sleep(2)
        return reply()

    provider.append(respond)
    response = await client.post(path + suffix, json=base)
    assert response.status_code == 504
    assert (await client.get("ai/calls")).json()["data"]["rows"][0][
        "error"
    ] == "timeout"


async def test_stop(client: httpx.AsyncClient, path: str, provider: list) -> None:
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
    req = client.build_request("POST", path + suffix, json=base)
    first = True

    async def receive() -> dict:
        nonlocal first
        if first:
            first = False
            return {"type": "http.request", "body": req.content}
        await signal.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        if b"event: delta" in message.get("body", b""):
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
            send,
        ),
        3,
    )
    assert signal.is_set()
    await asyncio.wait_for(closed.wait(), 1)
    log = (await client.get("ai/calls")).json()["data"]["rows"][0]
    assert log["status"] == "stopped" and log["total_tokens"] is None
    provider.clear()

    async def retry(req: httpx.Request) -> httpx.Response:
        return reply()

    provider.append(retry)
    assert (await client.post(path + suffix, json=base)).status_code == 200
