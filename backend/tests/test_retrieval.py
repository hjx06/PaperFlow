import asyncio
from pathlib import Path

import pymupdf
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.db.session import sessions
from app.models.retrieval import Chunk, Job
from app.rag import jobs, parse, vectors
from app.rag.evidence import Evidence, Scope
from app.rag.search import fuse, retrieve, terms

from .test_accounts import enter, pytestmark  # noqa:F401
from .test_library import pdf, send


@pytest.fixture
async def paper(
    client: AsyncClient, account: dict, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> int:
    monkeypatch.setattr(settings, "model_dir", tmp_path / "absent")
    monkeypatch.setattr(settings, "vector_dir", tmp_path / "vectors")
    await enter(client, account)
    return (await send(client, pdf("a"))).json()["data"]["id"]


def req(ids: list[int]) -> dict:
    return {"query": "PaperFlow", "mode": "bm25", "scope": {"ids": ids}}


async def build(c: AsyncClient, key: int, force: bool = False) -> dict:
    assert (
        await c.post(f"papers/{key}/index", params={"rebuild": force})
    ).status_code == 200
    assert await jobs.run_one()
    return (await c.get(f"papers/{key}/index")).json()["data"]


async def test_keyword(client: AsyncClient, paper: int) -> None:
    c = client
    j = await build(c, paper)
    assert j["status"] == "keyword" and j["chunks"] == 1
    r = await c.post("retrieval/search", json=req([paper]))
    hit = Evidence.model_validate(r.json()["data"]["items"][0])
    assert hit.page == 1 and hit.boxes and hit.version == j["id"]
    assert not (await c.post("retrieval/search", json=req([]))).json()["data"]["items"]
    assert (
        await c.post("retrieval/search", json={**req([paper]), "mode": "vector"})
    ).status_code == 409
    url = f"papers/{paper}/evidence/{hit.chunk_id}"
    assert (await c.get(url)).status_code == 200
    await c.delete(f"papers/{paper}")
    assert (await c.get(url)).status_code == 404
    assert (await c.post("retrieval/search", json=req([paper]))).status_code == 404
    await c.post(f"papers/{paper}/restore")
    assert (await c.get(url)).status_code == 200
    await c.delete(f"papers/{paper}/index")
    assert (await c.get(url)).status_code == 404
    assert (await c.get(f"papers/{paper}/content")).status_code == 200
    async with sessions() as db:
        assert not await db.scalar(select(Chunk).where(Chunk.version == j["id"]))


@pytest.mark.parametrize("admin", [False, True])
async def test_isolate(
    client: AsyncClient, paper: int, account: dict, admin: bool
) -> None:
    c = client
    job = await build(c, paper)
    hit = (await c.post("retrieval/search", json=req([paper]))).json()["data"]["items"][
        0
    ]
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
    assert (
        await c.post("retrieval/search", json=req([paper, other]))
    ).status_code == 404
    assert (
        await c.post("indexes/batch", json={"ids": [other, paper]})
    ).status_code == 404
    assert (await c.get(f"papers/{other}/index")).json()["data"]["status"] == "none"
    for url in (
        f"papers/{paper}/index",
        f"index-jobs/{job['id']}",
        f"papers/{other}/evidence/{hit['chunk_id']}",
    ):
        assert (await c.get(url)).status_code == 404
    assert (await c.post(f"index-jobs/{job['id']}/cancel")).status_code == 404
    assert (await c.delete(f"papers/{paper}/index")).status_code == 404


async def test_cancel(client: AsyncClient, paper: int) -> None:
    url = f"papers/{paper}/index"
    a, b = await asyncio.gather(client.post(url), client.post(url))
    assert a.json()["data"]["id"] == b.json()["data"]["id"]
    key = a.json()["data"]["id"]
    assert (await client.post(f"index-jobs/{key}/cancel")).status_code == 200
    assert (await client.get(url)).json()["data"]["status"] == "cancelled"
    assert (await build(client, paper))["id"] != key


async def test_recycle_during_build(
    client: AsyncClient, paper: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = client
    url = f"papers/{paper}"
    await c.post(url + "/index")
    old = jobs.step

    async def interrupt(job: Job, **fields: object) -> None:
        await c.delete(url)
        await old(job, **fields)

    monkeypatch.setattr(jobs, "step", interrupt)
    await jobs.run_one()
    await c.post(url + "/restore")
    assert (await c.get(url + "/index")).json()["data"]["status"] == "cancelled"


async def test_scan(client: AsyncClient, paper: int) -> None:
    with pymupdf.open() as doc:
        doc.new_page()
        key = (await send(client, doc.tobytes())).json()["data"]["id"]
    j = await build(client, key)
    assert j["status"] == "empty" and j["skipped"] == 1


async def test_failed_rebuild(
    client: AsyncClient, paper: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = await build(client, paper)

    def failure(*args: object) -> None:
        raise OSError("private-path")

    monkeypatch.setattr(parse, "read_page", failure)
    j = await build(client, paper, True)
    assert j["status"] == "failed" and "private" not in j["error"]
    async with sessions() as db:
        uid = (await db.get(Job, old["id"])).user_id
    data = await retrieve(uid, Scope(ids=[paper]), "paperflow", mode="bm25")
    assert data.items[0].version == old["id"]
    assert (
        Evidence.model_validate_json(data.items[0].model_dump_json()) == data.items[0]
    )


async def test_folder(client: AsyncClient, paper: int) -> None:
    await build(client, paper)
    f = (await client.post("folders", json={"name": "scope"})).json()["data"]["id"]
    body = {**req([]), "scope": {"folder": f}}
    assert not (await client.post("retrieval/search", json=body)).json()["data"][
        "items"
    ]
    await client.post(
        "papers/batch", json={"action": "move", "ids": [paper], "folder_id": f}
    )
    assert (await client.post("retrieval/search", json=body)).json()["data"]["items"]


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
async def test_crop(tmp_path: Path, angle: int) -> None:
    path = tmp_path / "origin.pdf"
    with pymupdf.open() as d:
        p = d.new_page(width=550, height=720)
        p.insert_text((100, 190), "Repeated")
        p.insert_text((315, 190), "Repeated")
        p.set_cropbox(pymupdf.Rect(38, 51, 512, 681))
        p.set_rotation(angle)
        d.save(path)
    left, right = parse.read_page(path, 0)
    assert left.box[0] == pytest.approx(100) and right.box[0] == pytest.approx(315)
    assert left.box[1] < 530 < left.box[3]


async def test_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "chunk_size", 128)
    data = [
        parse.Line("论" * 40 + str(i), (0, i, 100, i + 1), 0, i, 100, i + 1)
        for i in range(11)
    ]
    chunks = parse.chunks(data, set())
    assert len(chunks) > 1 and chunks[-1]["text"].endswith("10")
    assert parse.chunks(data, set()) == chunks
    assert "bge-m3" in terms("BGE-M3 F1 3.2 中英文")
    assert fuse({"a": ["1", "2"], "b": ["3", "2"]})[0] == "2"
    assert not vectors.available()


async def test_storage_failure(
    client: AsyncClient, paper: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = await build(client, paper)

    def disk_full(*args: object) -> None:
        raise OSError("storage full")

    monkeypatch.setattr(vectors, "available", lambda: True)
    monkeypatch.setattr(vectors, "load", lambda: None)
    monkeypatch.setattr(vectors, "upsert", disk_full)
    failed = await build(client, paper, True)
    assert failed["status"] == "failed"
    response = await client.post("retrieval/search", json=req([paper]))
    assert response.json()["data"]["items"][0]["version"] == first["id"]
    # Simulate losing the vector directory after publication.
    async with sessions.begin() as db:
        old = await db.get(Job, first["id"])
        assert old and old.active
        old.status = "ready"
    response = await client.post(
        "retrieval/search", json={**req([paper]), "mode": "vector"}
    )
    assert response.status_code == 503
    assert (await client.get("retrieval/status")).json()["data"]["modes"] == ["bm25"]
    assert (await client.post("retrieval/search", json=req([paper]))).json()["data"][
        "items"
    ]
