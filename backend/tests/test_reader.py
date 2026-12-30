from typing import Any

import pymupdf
import pytest
from httpx import AsyncClient

from .test_accounts import enter, pytestmark  # noqa: F401
from .test_library import send

pos = {"page": 2, "position": 0.65, "mode": "custom", "zoom": 1.5, "rotation": 90}
mark = {
    "page": 2,
    "rects": [[10, 20, 50, 30], [10, 10, 30, 20]],
    "quote": "跨行摘录",
    "color": "mint",
    "note": "中文",
}


async def upload(c: AsyncClient) -> str:
    with pymupdf.open() as d:
        d.new_page()
        d.new_page()
        data = (await send(c, d.tobytes())).json()["data"]
    return "papers/" + str(data["id"])


@pytest.fixture
async def path(client: AsyncClient, account: dict) -> str:
    await enter(client, account)
    return await upload(client)


async def test_progress(client: AsyncClient, path: str) -> None:
    c = client
    other = await upload(c)
    assert (await c.get(path + "/progress")).json()["data"] is None
    for url, page in [(path, 2), (other, 2), (path, 1)]:
        response = await c.put(url + "/progress", json={**pos, "page": page})
        assert response.status_code == 200
    latest = (await c.get("reading/recent?size=1")).json()["data"][0]
    assert latest["page"] == 1 and latest["paper_id"] == int(path.split("/")[-1])
    assert (await c.get(path + "/progress")).json()["data"]["rotation"] == 90


async def test_marks(client: AsyncClient, path: str) -> None:
    c = client
    url = path + "/annotations"
    created = await c.post(url, json=mark)
    assert created.status_code == 201
    row = created.json()["data"]
    assert row["rects"] == mark["rects"] and "user_id" not in row
    suffix = "/annotations/" + str(row["id"])
    other = await upload(c)
    assert (await c.delete(other + suffix)).status_code == 404
    assert (await c.patch(other + suffix, json={"note": "a"})).status_code == 404
    revised = (
        await c.patch(path + suffix, json={"color": "blue", "note": "<b>摘要</b>"})
    ).json()["data"]
    assert revised["note"] == "<b>摘要</b>" and revised["color"] == "blue"
    assert (await c.delete(path + suffix)).status_code == 200
    assert (await c.get(url)).json()["data"] == []


@pytest.mark.parametrize(
    "bad",
    [
        {"page": 3},
        {"page": 0},
        {"rects": []},
        {"rects": [[0, 0, 0, 1]]},
        {"rects": [[0, 1, 2, 1e10]]},
        {"rects": [[0, 0, 1, "NaN"]]},
        {"rects": [[1, 2, 3, 4]] * 257},
        {"color": "red"},
        {"quote": " "},
        {"note": "a" * 8001},
        {"user_id": 2},
    ],
)
async def test_bad_mark(client: AsyncClient, path: str, bad: dict[str, Any]) -> None:
    assert (
        await client.post(path + "/annotations", json={**mark, **bad})
    ).status_code == 422


async def test_bad_progress(client: AsyncClient, path: str) -> None:
    for bad in [
        {"position": 1.1},
        {"rotation": 33},
        {"zoom": 5},
        {"page": 3},
        {"user_id": 1},
    ]:
        assert (
            await client.put(path + "/progress", json={**pos, **bad})
        ).status_code == 422


@pytest.mark.parametrize("mode", ["trash", "admin", "other"])
async def test_access(client: AsyncClient, path: str, account: dict, mode: str) -> None:
    c = client
    assert (await c.get(path + "/content")).content.startswith(b"%PDF")
    await c.put(path + "/progress", json=pos)
    mid = (await c.post(path + "/annotations", json=mark)).json()["data"]["id"]
    key = f"/annotations/{mid}"
    if mode == "trash":
        await c.delete(path)
        assert (await c.get(path + "/download")).status_code == 200
    else:
        await enter(
            c,
            {
                **account,
                "username": account["username"] + "b",
                "email": "b" + account["email"],
            },
            mode == "admin",
        )
        assert (await c.get(path + "/download")).status_code == 404
    for method, suffix, data in [
        ("GET", "/content", None),
        ("GET", "/progress", None),
        ("PUT", "/progress", pos),
        ("GET", "/annotations", None),
        ("POST", "/annotations", mark),
        ("PATCH", key, {"note": "x"}),
        ("DELETE", key, None),
    ]:
        assert (await c.request(method, path + suffix, json=data)).status_code == 404
    assert not (await c.get("reading/recent")).json()["data"]
    if mode == "trash":
        await c.post(path + "/restore")
        assert (await c.get(path + "/annotations")).json()["data"][0]["note"] == "中文"
        assert (await c.get(path + "/progress")).json()["data"]["page"] == 2
