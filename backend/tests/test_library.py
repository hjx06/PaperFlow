"""只在专用 MySQL 库使用临时目录与合成 PDF 验证端到端接口。"""

import asyncio
from pathlib import Path
from urllib.parse import unquote

import pymupdf
import pytest
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.pdf_store import paper_path

from .test_accounts import enter, pytestmark  # noqa: F401


def pdf(title: str = "", encrypted: bool = False) -> bytes:
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 40), "PaperFlow test document")
        doc.set_metadata(
            {"title": title, "author": "Integration Test", "creationDate": "D:19990101"}
        )
        if encrypted:
            return doc.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="locked",
                owner_pw="owner",
            )
        return doc.tobytes()


async def send(c: AsyncClient, data: bytes, name: str = "中文论文.pdf") -> Response:
    return await c.post(
        "papers/upload", files={"file": (name, data, "application/pdf")}
    )


async def create(c: AsyncClient, kind: str, name: str) -> int:
    r = await c.post(kind, json={"name": name})
    assert r.status_code == 201
    return r.json()["data"]["id"]


@pytest.fixture
async def library(client: AsyncClient, account: dict) -> AsyncClient:
    await enter(client, account)
    return client


@pytest.mark.parametrize(
    ("kind", "status"),
    [
        ("empty", 422),
        ("broken", 422),
        ("fake", 422),
        ("encrypted", 422),
        ("large", 413),
        ("suffix", 422),
        ("path", 422),
        ("zero", 422),
    ],
)
async def test_rejected(
    library: AsyncClient, kind: str, status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "max_file_mb", 1)
    data = {
        "empty": b"",
        "broken": b"%PDF-1.4\ncorrupt",
        "fake": b"not pdf",
        "large": b"P" * 1048577,
        "zero": b"%PDF-1.4\n1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj\n2 0 obj <</Type/Pages/Count 0/Kids[]>>endobj\ntrailer <</Root 1 0 R>>\n%%EOF",
    }.get(kind, pdf(encrypted=kind == "encrypted"))
    name = {"suffix": "text.txt", "path": "../test.pdf"}.get(kind, "file.pdf")
    assert (await send(library, data, name)).status_code == status
    assert not list(settings.storage_dir.rglob("*.pdf"))


async def test_roundtrip(library: AsyncClient) -> None:
    c = library
    data = pdf()
    r = await send(c, data)
    assert r.status_code == 201
    paper = r.json()["data"]
    assert (
        paper["year"] is None and paper["pages"] == 1 and paper["title"] == "中文论文"
    )
    assert not {"user_id", "sha256", "storage_key"} & paper.keys()
    url = "papers/" + str(paper["id"])
    download = await c.get(url + "/download")
    assert download.content == data and "中文论文.pdf" in unquote(
        download.headers["content-disposition"]
    )
    assert (await send(c, pdf("Another"))).status_code == 201
    assert (await send(c, data, "别名.pdf")).json()["code"] == 31001
    await c.delete(url)
    assert (await send(c, data)).json()["code"] == 31002
    for _ in range(2):
        assert (await c.post(url + "/restore")).status_code == 200
    assert len(list(settings.storage_dir.rglob("*.pdf"))) == 2


async def test_parallel(library: AsyncClient) -> None:
    data = pdf()
    pair = await asyncio.gather(send(library, data), send(library, data))
    assert sorted(r.status_code for r in pair) == [201, 409]
    assert len(list(settings.storage_dir.rglob("*.pdf"))) == 1


async def test_organize(library: AsyncClient) -> None:
    c = library
    folder = await create(c, "folders", " 文献 ")
    assert (await c.post("folders", json={"name": "文献"})).status_code == 409
    tags = [await create(c, "tags", key) for key in ("NLP", "RAG")]
    assert (await c.patch(f"tags/{tags[0]}", json={"name": "检索"})).status_code == 200
    ids = [(await send(c, pdf(t))).json()["data"]["id"] for t in ("Title A", "Title B")]
    for key in ids:
        url = f"papers/{key}"
        result = await c.patch(
            url,
            json={
                "year": 2024,
                "authors": "张三",
                "doi": "10.12/demo",
                "folder_id": folder,
                "tag_ids": tags,
            },
        )
        assert result.status_code == 200 and len(result.json()["data"]["tags"]) == 2
        for _ in range(2):
            assert (await c.put(url + "/favorite", json={"favorite": True})).json()[
                "data"
            ]["favorite"]
    for q in ("Title", "张三", "10.12/demo", "中文"):
        listing = (
            await c.get(
                "papers",
                params={
                    "q": q,
                    "tag": tags[0],
                    "folder": folder,
                    "favorite": True,
                    "year": 2024,
                    "size": 1,
                    "page": 2,
                    "sort": "title",
                },
            )
        ).json()["data"]
        assert listing["total"] == 2 and listing["items"][0]["id"] == ids[1]
    assert (await c.post("papers/batch", json={"ids": ids, "action": "trash"})).json()[
        "data"
    ] == 2
    assert (await c.get("papers/overview")).json()["data"]["total"] == 0
    assert (await c.get("papers?trash=true")).json()["data"]["total"] == 2
    await c.delete(f"folders/{folder}")
    await c.delete(f"tags/{tags[1]}")
    await c.post("papers/batch", json={"ids": ids, "action": "restore"})
    overview = (await c.get("papers/overview")).json()["data"]
    assert overview["unfiled"] == overview["favorites"] == 2
    assert len(overview["recent"][0]["tags"]) == 1


@pytest.mark.parametrize("admin", [True, False])
async def test_isolation(library: AsyncClient, account: dict, admin: bool) -> None:
    c = library
    data = pdf()
    a = (await send(c, data)).json()["data"]["id"]
    f = await create(c, "folders", "A")
    t = await create(c, "tags", "A")
    await enter(
        c,
        {
            **account,
            "username": account["username"] + "b",
            "email": "b" + account["email"],
        },
        admin,
    )
    assert (await c.get("papers/overview")).json()["data"]["total"] == 0
    b = (await send(c, data)).json()["data"]["id"]
    for method, url, body in [
        ("GET", f"papers/{a}", None),
        ("GET", f"papers/{a}/download", None),
        ("PATCH", f"papers/{a}", {"title": "x"}),
        ("DELETE", f"papers/{a}", None),
        ("POST", f"papers/{a}/restore", None),
        ("PUT", f"papers/{a}/favorite", {"favorite": True}),
        ("PATCH", f"papers/{b}", {"folder_id": f}),
        ("PATCH", f"papers/{b}", {"tag_ids": [t]}),
        ("DELETE", f"tags/{t}", None),
        ("DELETE", f"folders/{f}", None),
        ("POST", "papers/batch", {"ids": [b, a], "action": "trash"}),
        ("POST", "papers/batch", {"ids": [b], "action": "tag", "tag_id": t}),
    ]:
        assert (await c.request(method, url, json=body)).status_code == 404
    assert (await c.get("papers")).json()["data"]["total"] == 1
    assert (await c.get("papers?user_id=42")).status_code == 422


@pytest.mark.parametrize("failure", ["disk", "db", "missing"])
async def test_compensation(
    library: AsyncClient, failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        raise OSError("test failure")

    async def db_fail(*args: object) -> None:
        raise RuntimeError("database unavailable")

    with pytest.raises(ValueError):
        paper_path(1, "../unknown")
    if failure == "disk":
        monkeypatch.setattr(Path, "hardlink_to", fail)
    if failure == "db":
        monkeypatch.setattr(AsyncSession, "refresh", db_fail)
    r = await send(library, pdf())
    if failure == "missing":
        next(settings.storage_dir.rglob("*.pdf")).unlink()
        url = "papers/" + str(r.json()["data"]["id"]) + "/download"
        assert (await library.get(url)).status_code == 404
    else:
        assert r.status_code in (503, 500)
        assert (await library.get("papers")).json()["data"]["total"] == 0
    assert not list(settings.storage_dir.rglob("*.pdf"))


async def test_batch_targets(library: AsyncClient) -> None:
    c = library
    tag = await create(c, "tags", "批量测试")
    folder = await create(c, "folders", "批量测试")
    ids = [(await send(c, pdf(str(i)))).json()["data"]["id"] for i in range(3)]
    for action, target in [("tag", {"tag_id": tag}), ("move", {"folder_id": folder})]:
        for _ in range(2):
            res = await c.post(
                "papers/batch", json={"ids": ids, "action": action, **target}
            )
            assert res.json()["data"] == 3
    res = await c.get(
        "papers", params={"tag": tag, "folder": folder, "page": 2, "size": 2}
    )
    assert res.json()["data"]["total"] == 3
    assert [r["id"] for r in res.json()["data"]["items"]] == ids[:1]
    for payload in [
        {"action": "move", "ids": ids},
        {"action": "tag", "ids": ids},
        {"action": "trash", "ids": ids * 34},
    ]:
        assert (await c.post("papers/batch", json=payload)).status_code == 422
    assert (await c.get("papers?sort=invalid")).status_code == 422
    assert (await c.get("papers?q=%25")).json()["data"]["total"] == 0
