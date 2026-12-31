"""离线、独立测试库。先固定文献与目标段，再运行三种检索。"""

import asyncio
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from statistics import mean

import httpx
import psutil
import pymupdf as pdf

root = Path(__file__).resolve().parents[1]
base = root / ".runtime"
out = base / "evaluation6"
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root / "backend"))

BOOKS = {
    "A": (
        "Evaluating Evidence Retrieval",
        [
            "Two independent reviewers judged relevance against a gold standard.",
            "On the held-out test set, BGE-M3 reached an F1 score of 0.87.",
            "Inter-\nannotator agreement was measured using Cohen's kappa.",
        ],
    ),
    "B": (
        "城市交通与客流预测",
        [
            "为减轻通勤拥堵，研究人员在早高峰缩短了公交发车间隔。",
            "雨天的轨道交通客流比晴天增加百分之十二。",
            "客流预测模型使用连续七天的进站记录估计次日需求。",
        ],
    ),
    "C": (
        "Solar Energy Storage",
        [
            "A lithium battery stores surplus electricity until sunset.",
            "Insulation reduced heat loss by 3.2 percent during winter.",
            "Cloud cover decreases the electrical output of rooftop solar panels.",
        ],
    ),
    "D": (
        "临床图像分类与复核",
        [
            "两名放射科医生独立标注肺部影像，分歧交由第三人复核。",
            "影像分类算法在验证集上的 F1 值为 0.82。",
            "为防止数据泄漏，同一患者的图像只能出现在一个数据子集。",
        ],
    ),
}
# 前三个是开发集，其余保留。每条只接受一篇、一页、一处指定原文。
LABELS = [
    ("BGE-M3 F1 0.87", "A2"),
    ("光伏板在多云时的发电量如何变化", "C3"),
    ("公交发车间隔", "B1"),
    ("作者如何验证检索结果的准确性？", "A1"),
    ("interannotator agreement", "A3"),
    ("降水对地铁乘客数量有什么影响", "B2"),
    ("How many days of station entries were used to predict demand?", "B3"),
    ("太阳落山前用什么储存多余电能", "C1"),
    ("3.2 percent heat loss", "C2"),
    ("谁来解决医生意见不一致的问题", "D1"),
    ("影像分类 F1 0.82", "D2"),
    ("How was patient overlap prevented across splits?", "D3"),
    ("深海珊瑚的寿命", ""),
    ("How were medieval manuscripts dated?", ""),
    ("木星大气含有哪些气体", ""),
]


def samples() -> None:
    for key, (title, lines) in BOOKS.items():
        with pdf.open() as d:
            for i, txt in enumerate(lines, 1):
                page = d.new_page(width=660, height=810)
                page.insert_text(
                    (62, 44), "RESEARCH NOTES     /     TEST EDITION", fontsize=9
                )
                page.insert_text(
                    (62, 110), f"{i}. Research methods", fontname="tibo", fontsize=23
                )
                page.insert_text((62, 172), "Evidence should be reviewed.", fontsize=12)
                page.insert_text((62, 192), "Baseline observations only.", fontsize=12)
                x = 348 if key == "A" and i == 1 else 62
                y = 172 if x == 348 else 260
                if x == 348:
                    page.insert_text(
                        (x, y), "Evidence should be reviewed.", fontsize=12
                    )
                    y += 19
                    txt = txt.replace("relevance against", "relevance\nagainst")
                page.insert_text(
                    (x, y),
                    txt,
                    fontname="china-s" if key in ("B", "D") else "tiro",
                    fontsize=12,
                )
                page.insert_text((62, 740), "End of observations.", fontsize=10)
                if i == 2:
                    page.set_cropbox(pdf.Rect(22, 12, 632, 792))
                if i == 3:
                    page.set_rotation(90)
            if key == "D":
                img = d.new_page()
                img.draw_rect(pdf.Rect(10, 10, 120, 110), fill=(0.2, 0.4, 0.7))
            d.set_metadata({"title": title})
            d.save(out / f"{key}.pdf")


async def evaluate() -> None:
    cfg = json.loads((base / "stage2.json").read_text())
    if not re.fullmatch(r"paperflow_test_[a-z0-9]+", cfg["DB_NAME"]):
        raise SystemExit("需要测试库")
    os.environ.update(cfg)
    os.environ.update(
        DB_HOST="127.0.0.1",
        DB_PORT="3308",
        # 每轮使用独立 Chroma 目录，避免旧实验的近邻图影响按用户过滤后的候选数量。
        VECTOR_DIR=str(out / ("vectors-" + secrets.token_hex(5))),
        STORAGE_DIR=str(out / "storage"),
        LLM_API_KEY="",
        JWT_SECRET=secrets.token_hex(32),
        MODEL_DIR=str(out / "model"),
        CORS_ORIGINS='["http://test"]',
    )
    from app.db.session import engine
    from app.main import app
    from app.rag import jobs, vectors
    from app.rag.evidence import Scope
    from app.rag.search import retrieve

    if not vectors.available():
        raise SystemExit(
            "请先运行 scripts/prepare-model.py --dir .runtime/evaluation6/model"
        )
    samples()
    proc = psutil.Process()
    cpu = time.process_time()
    start = time.perf_counter()
    name = "eval" + secrets.token_hex(6)
    password = secrets.token_hex(16) + "Qa5"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test/api/v1/",
        headers={"origin": "http://test"},
    ) as c:
        await c.post(
            "auth/register",
            json={
                "username": name,
                "email": name + "@example.org",
                "password": password,
            },
        )
        data = (
            await c.post(
                "auth/login",
                json={"account": name, "password": password, "remember": False},
            )
        ).json()["data"]
        uid = data["user"]["id"]
        c.headers["Authorization"] = "Bearer " + data["access_token"]
        mapping = {}
        for code in BOOKS:
            res = await c.post(
                "papers/upload",
                files={
                    "file": (
                        code + ".pdf",
                        (out / (code + ".pdf")).read_bytes(),
                        "application/pdf",
                    )
                },
            )
            mapping[res.json()["data"]["id"]] = code
        ts = time.perf_counter()
        vectors.load()
        load = time.perf_counter() - ts
        ts = time.perf_counter()
        result = await c.post("indexes/batch", json={"ids": list(mapping)})
        assert result.status_code == 200, result.status_code
        for _ in BOOKS:
            assert await jobs.run_one(uid)
        build = time.perf_counter() - ts
        states = (await c.post("indexes/status", json={"ids": list(mapping)})).json()[
            "data"
        ]
        assert all(j["status"] == "ready" for j in states), states
        print("built", build, flush=True)
        report = [
            "# 本地检索对比实验",
            "",
            "固定合成样本，前 3 条为开发集，第 4 至 12 条为保留集，末 3 条无答案。文献字母后接物理页码。命中要求文献、页码及完整目标句均正确，忽略空白，同页其他句不算命中。MRR@5 未命中记 0。表格单元为首位页 / 正确名次 / 毫秒。",
            "",
            "|查询|目标|BM25|BGE-M3 INT8|RRF|",
            "|---|---|---|---|---|",
        ]
        metrics = {m: [] for m in ("bm25", "vector", "hybrid")}
        for question, gold in LABELS:
            line = [question, gold or "无"]
            for mode, records in metrics.items():
                ts = time.perf_counter()
                result = await retrieve(uid, Scope(), question, 5, mode)
                ms = (time.perf_counter() - ts) * 1000
                targets = [mapping[e.paper_id] + str(e.page) for e in result.items]
                rank = 0
                for i, (target, e) in enumerate(
                    zip(targets, result.items, strict=True), 1
                ):
                    if target == gold and "".join(
                        BOOKS[gold[0]][1][int(gold[1]) - 1].split()
                    ) in "".join(e.text.split()):
                        rank = i
                        break
                records.append((rank, ms, bool(targets)))
                line.append(
                    f"{targets[0] if targets else '—'} / {rank or '—'} / {ms:.1f}"
                )
            report.append("|" + "|".join(line) + "|")
        report += [
            "",
            "|模式|样本|Hit@1|Hit@5|MRR@5|平均 ms|无答案误返|",
            "|---|---|---|---|---|---|---|",
        ]
        for mode, rows in metrics.items():
            for label, s in [("全部", rows[:12]), ("保留", rows[3:12])]:
                ranks = [r[0] for r in s]
                report.append(
                    f"|{mode}|{label}|{mean(i == 1 for i in ranks):.3f}|{mean(i > 0 for i in ranks):.3f}|{mean(1 / i if i else 0 for i in ranks):.3f}|{mean(i[1] for i in s):.1f}|{sum(r[2] for r in rows[12:])}/3|"
                )
        report += [
            "",
            f"4 篇 13 页，共 {sum(j['chunks'] for j in states)} 块。模型冷加载 {load:.2f} s，加载后首次建库 {build:.2f} s（含 Chroma 初始化），进程峰值工作集 {proc.memory_info().peak_wset / 1048576:.1f} MiB。上传至查询结束墙钟 {time.perf_counter() - start:.2f} s，进程 CPU 时间 {time.process_time() - cpu:.2f} s。耗时含本地 MySQL 授权和召回，不含浏览器网络。",
        ]
        (out / "report.md").write_text("\n".join(report) + "\n", encoding="utf8")
        print("\n".join(report[-8:]))
        if "--qa" in sys.argv:
            chat = (await c.post("chat/sessions", json={})).json()["data"]["id"]
            for i, (question, _) in enumerate(LABELS + [("F1", None)]):
                r = await c.post(
                    f"chat/sessions/{chat}/prepare", json={"question": question}
                )
                assert r.status_code == 200, r.status_code
                data = r.json()["data"]
                codes = [
                    mapping[e["paper_id"]] + str(e["page"]) for e in data["sources"]
                ]
                print(i + 1, codes, data["context"]["notice"], bool(data["ticket"]))
                if i in [3, 12, 13, 14]:
                    assert not data["ticket"]
                for e in data["sources"]:
                    source = (
                        await c.get(
                            f"chat/messages/{data['id']}/citations/{e['citation']}"
                        )
                    ).json()["data"]
                    assert all(
                        source[k] == e[k]
                        for k in (
                            "chunk_id",
                            "paper_id",
                            "page",
                            "boxes",
                            "citation",
                            "version",
                            "text",
                        )
                    )
    await engine.dispose()


if __name__ == "__main__":
    if "--samples" in sys.argv:
        samples()
    else:
        asyncio.run(evaluate())
