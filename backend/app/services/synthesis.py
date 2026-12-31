"""综述只接收本次授权的材料，候选稿不直接覆盖工作稿。"""

import json
import re
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.deepseek import ModelError, configured
from app.core.config import settings
from app.db.session import sessions
from app.models.writing import Draft, Version
from app.repositories import writing as repo
from app.repositories.ai import now, reserve
from app.schemas.writing import Answer, Manuscript, Prepare, Send
from app.services.review_plan import evidence_map, instructions, plan


def risk(text: str) -> str:
    for clause in re.split(r"[。；！？!?，,;\n]", text):
        if re.search(r"分母.{0,10}(?:相同|不同|一致|相等|相异)", clause) and not re.search(
            r"不能|不可|无法|是否|未必|不一定|尚不|未说明|缺乏|未证实|未给出", clause
        ):
            return "请核对样本集合和统计单位，评价事件不同不能证明分母不同"
    if re.search(
        r"含(?:有)?答案(?:的)?段落(?:数|占|比例)|段落中包含答案的比例|(?:检索)?段落所占百分比|以段落数为分母|段落总数|评价对象是段落|段落而非问题|比例.*?含答案段落",
        text,
    ):
        return "请核对命中率的分母和评价对象"
    if (
        "ICT" in text
        and "DPR" in text
        and re.search("局限|缺陷|成本|开销|不足", text)
        and not re.search("前人|既有|此前|早期|并非|而非", text)
    ):
        return "请核对预训练成本所属工作"
    if re.search("转化率|条件答对率|阅读损失|损失了", text) and re.search(r"\d", text):
        return "请核对逐题交集，汇总比例不能推出转化率"
    if re.search("证明.{0,18}(仅|只)|完全归因|唯一原因", text):
        return "请核对变化因素和其他可能解释"
    if re.search("百分点|%|％|±|排名|最佳|显著|优于|高于|低于", text):
        return "实验数值与可比性待核实"
    return ""


async def material(db: AsyncSession, d: Draft, section: str | None) -> dict:
    doc = await repo.version(db, d)
    src = await repo.sources(db, d.user_id, doc["refs"])
    if not src or len(src) != len(doc["refs"]):
        raise repo.conflict("请补充有效原文或移除失效来源")
    parts = [s for s in doc["sections"] if not section or s["id"] == section]
    if not parts:
        raise repo.conflict()
    papers = {s["paper_id"] for s in src.values()}
    if doc["multi"] and len(papers) < 2:
        raise repo.conflict("多篇综述至少需要两篇论文")
    ns = await repo.notes(db, d.user_id, doc["notes"])
    rows = plan(doc, {n.id: n.refs for n in ns})
    indices = [
        i for i, s in enumerate(doc["sections"]) if not section or s["id"] == section
    ]
    i = indices[0]
    if (
        not section
        and sum(s.get("target", 0) or 1 for s in doc["sections"]) > doc["target"]
    ):
        raise repo.conflict("各节目标之和超出全文篇幅，请调整目标")
    return {
        "strategy": doc.get("strategy", "比较不同方法"),
        "previous": [
            {"id": p["id"], "text": p["text"]}
            for p in doc["sections"][i - 1]["paragraphs"]
            if p["text"] and p["refs"]
        ]
        if section and i
        else [],
        "neighbors": {
            "前节": rows[i - 1]["title"] if i else "",
            "后节": rows[i + 1]["title"] if i + 1 < len(rows) else "",
        }
        if section
        else {},
        "model": settings.llm_model,
        "output": settings.llm_max_tokens,
        "budget": settings.compare_budget,
        "revision": d.revision,
        "section": section,
        "question": doc["question"],
        "title": doc["title"],
        "language": doc["language"],
        "target": rows[i]["target"] if section else doc["target"],
        "outline": [rows[j] for j in indices],
        "items": [src[k] for k in doc["refs"]],
        "personal": [
            {"id": n.id, "refs": n.refs, "body": n.body, "revision": n.revision}
            for n in ns
            if n.body and not set(n.refs) - set(doc["refs"])
        ],
        "multi": doc["multi"],
    }


async def prepare(db: AsyncSession, d: Draft, b: Prepare) -> dict:
    if d.state == "running" or d.revision != b.revision:
        raise repo.conflict()
    data = await material(db, d, b.section)
    d.ticket = uuid4().hex
    d.expires = now() + timedelta(minutes=10)
    d.offer = {"hash": repo.fingerprint(data), "section": b.section}
    return dict(**data, ticket=d.ticket, configured=configured())


def select_material(data: dict, b: Send) -> tuple[str, list[int]]:
    selected = [s for s in data["items"] if s["key"] in b.keys]
    if not selected or [s["key"] for s in selected] != b.keys:
        raise repo.conflict()
    ids = [s["paper_id"] for s in selected]
    if not data.get("section") and set(ids) != {s["paper_id"] for s in data["items"]}:
        raise repo.conflict("每篇请至少保留一段")
    private = [
        n["body"]
        for n in data["personal"]
        if n["id"] in b.private and set(n["refs"]) <= set(b.keys)
    ]
    if len(private) != len(b.private) or (
        private and len(selected) != len(data["items"])
    ):
        raise repo.conflict("排除原文后不能同时发送个人笔记")
    previous = [p["text"] for p in data.get("previous", []) if p["id"] in b.previous]
    if len(previous) != len(b.previous) or (
        previous and len(selected) != len(data["items"])
    ):
        raise repo.conflict("请先取消前文要点，避免重新发送已排除的原文")
    cost = sum(len(s["text"]) for s in selected) + sum(map(len, private + previous))
    if cost > data["budget"] or any(
        sum(len(s["text"]) for s in selected if s["paper_id"] == pid)
        > data["budget"] // len(set(ids))
        for pid in set(ids)
    ):
        raise repo.conflict("全文或单篇超出预算，请减少材料")
    obj = {k: data[k] for k in ("question", "title", "language", "target", "outline")}
    obj["mode"] = "多篇综合" if len(set(ids)) > 1 else "单篇研读"
    obj["strategy"] = data.get("strategy", "比较不同方法")
    obj["neighbors"] = data.get("neighbors", {})
    numbers = {k: i for i, k in enumerate(b.keys, 1)}
    obj["outline"] = [
        {
            "title": r["title"],
            "task": r["task"],
            "target": r["target"],
            "refs": [numbers[k] for k in r["keys"] if k in numbers],
        }
        if isinstance(r, dict)
        else r
        for r in data["outline"]
    ]
    if (
        data.get("output")
        and data["target"] * (1.3 if data["language"] == "English" else 0.8)
        + 96 * len(data["outline"])
        + 48
        > data["output"]
    ):
        raise repo.conflict("预计输出超过模型上限，请缩短目标或仅重写一节")
    # 在最终勾选之后推导章节范围，排除的编号不能进入计划。
    for row in obj["outline"]:
        if isinstance(row, dict):
            refs = row["refs"] or list(numbers.values())
            row["scope"] = (
                "单篇发现"
                if len({ids[n - 1] for n in refs}) == 1
                else "分别归属，先核可比性"
            )
    obj["paper_groups"] = [
        [i + 1 for i, p in enumerate(ids) if p == pid] for pid in dict.fromkeys(ids)
    ]
    obj["personal"] = private
    obj["previous"] = previous
    obj["sources"] = [
        dict(
            number=i, **{k: s[k] for k in ("title", "authors", "year", "page", "text")}
        )
        for i, s in enumerate(selected, 1)
    ]
    obj["evidence_map"] = evidence_map(obj["sources"], obj["paper_groups"])
    # 放在长材料之后，避免模型漏填逐段类型。示例不含原文或个人资料。
    obj["output_contract"] = {
        "schema_version": 1,
        "sections": [
            {
                "index": 1,
                "paragraphs": [{"kind": "作者陈述", "text": "正文示例", "refs": [1]}],
                "gaps": [],
            }
        ],
    }
    return json.dumps(obj, ensure_ascii=False), ids


async def claim(db: AsyncSession, uid: int, key: int, b: Send, rid: str) -> tuple:
    d = await repo.owned(db, uid, Draft, key, True)
    if (
        not b.confirmed
        or d.state == "running"
        or d.ticket != b.ticket
        or not d.expires
        or d.expires <= now()
    ):
        raise repo.conflict("预览过期，请重新核对")
    data = await material(db, d, d.offer["section"])
    if repo.fingerprint(data) != d.offer["hash"]:
        raise repo.conflict()
    prompt, ids = select_material(data, b)
    if not configured():
        raise HTTPException(503, "模型未配置，可继续手动写作")
    call = await reserve(db, uid, rid, "synthesis")
    d.ticket = None
    d.request_id = rid
    d.state = "running"
    return call, (instructions(bool(data["section"])), prompt), (key, b.keys, ids)


def parse_answer(raw: str) -> Answer:
    def unique(pairs: list[tuple]) -> dict:
        if len(dict(pairs)) != len(pairs):
            raise ModelError("structure", "JSON 字段重复，请重新核对材料")
        return dict(pairs)

    fence = re.fullmatch(r"\s*```(?:json)?\s*(\{.*\})\s*```\s*", raw, re.I | re.S)
    try:
        data = json.loads(fence[1] if fence else raw, object_pairs_hook=unique)
    except (json.JSONDecodeError, RecursionError):
        raise ModelError(
            "structure", "JSON 不完整或夹有额外内容，请缩短篇幅后重新预览"
        ) from None
    return Answer.model_validate(data)


def compose(
    raw: str, doc: dict, section: str | None, keys: list[str], ids: list[int]
) -> dict:
    answer = parse_answer(raw)
    targets = [s for s in doc["sections"] if not section or s["id"] == section]
    if len(answer.sections) != len(targets):
        raise ValueError("章节数不符")
    used = set()
    for index, (s, g) in enumerate(zip(targets, answer.sections, strict=True), 1):
        if g.index != index or not (g.paragraphs or g.gaps):
            raise ValueError(f"第{index}节 章节错序或为空")
        arr = []
        for p in g.paragraphs:
            if max(p.refs) > len(keys):
                raise ValueError(f"第{index}节 引用编号超出本次材料")
            if len(p.refs) != len(set(p.refs)):
                raise ValueError(f"第{index}节 段落重复引用同一编号")
            if re.search(
                r"[\[\]<>]|https?://|第\s*\d+\s*页|总冠军|(?<!不能)(?<!无法)(?<!不可)直接排名",
                p.text,
            ):
                raise ValueError(f"第{index}节 正文含编号、链接或不允许的格式")
            papers = {ids[i - 1] for i in p.refs}
            cross = p.kind == "综合推断" or re.search(
                r"两篇论文|两项工作|两篇文献|两项研究|跨文献|两篇研究|两篇文章|both papers|both studies",
                p.text,
            )
            if cross and len(papers) < 2:
                raise ValueError(f"第{index}节 综合推断缺少另一篇证据")
            label = p.kind
            if p.kind == "分析推断":
                label = "综合推断" if len(papers) > 1 else "单篇推断"
            used.update(papers)
            arr.append(
                {
                    "id": uuid4().hex,
                    "kind": label,
                    "text": p.text,
                    "refs": [keys[i - 1] for i in p.refs],
                    "status": "AI 归纳，待复核",
                }
            )
        for q in g.gaps:
            if not q.endswith(("？", "?")) or re.search(r"[\[\]<>]|https?://", q):
                raise ValueError(f"第{index}节 证据缺口格式无效")
            arr.append(
                {
                    "id": uuid4().hex,
                    "kind": "待考证",
                    "text": q,
                    "refs": [],
                    "status": "待复核",
                }
            )
        s["paragraphs"] = arr
    if used != set(ids) and (used or not section):
        raise ValueError("未覆盖全部论文")
    return Manuscript.model_validate(doc).model_dump()


async def publish(
    uid: int, rid: str, raw: str, key: int, keys: list[str], ids: list[int]
) -> None:
    try:
        async with sessions.begin() as db:
            d = await repo.owned(db, uid, Draft, key, True)
            if d.request_id != rid or d.state != "running":
                raise ValueError("材料摘要变化")
            section = d.offer["section"]
            if repo.fingerprint(await material(db, d, section)) != d.offer["hash"]:
                raise ValueError("材料摘要变化")
            doc = compose(raw, await repo.version(db, d), section, keys, ids)
            v = (
                await db.scalar(
                    select(func.min(Version.revision)).where(
                        Version.draft_id == key, Version.revision < 0
                    )
                )
                or 0
            ) - 1
            db.add(
                Version(
                    draft_id=key,
                    revision=v,
                    label="章节候选稿" if section else "综述候选稿",
                    content=doc,
                )
            )
            d.state = "completed"
            d.offer = d.expires = None
    except HTTPException:
        raise ModelError("stale", "来源已变化，原稿已保留") from None
    except ValidationError as exc:
        # 不把模型原文或输入值带入错误与日志。
        issue = exc.errors(
            include_input=False, include_context=False, include_url=False
        )[0]
        code = issue["type"]
        loc = issue["loc"]
        where = "".join(
            f"第{x + 1}节" if i == 1 else f"第{x + 1}项"
            for i, x in enumerate(loc)
            if isinstance(x, int)
        )
        field = next(
            (
                x
                for x in reversed(loc)
                if x
                in (
                    "schema_version",
                    "refs",
                    "text",
                    "kind",
                    "index",
                    "gaps",
                    "paragraphs",
                    "sections",
                )
            ),
            "结构",
        )
        reason = {
            "json_invalid": "输出不是完整 JSON",
            "missing": "缺少必填字段",
            "literal_error": "分类不在约定范围",
            "extra_forbidden": "出现多余字段",
            "string_too_long": "段落或问题过长",
            "too_long": "引用或段落数量超限",
        }.get(code, "字段类型或取值无效")
        raise ModelError(
            "structure",
            f"{where} {field} {reason}，原稿已保留，请重新预览 · {rid}".lstrip(),
        ) from None
    except ValueError as exc:
        if re.sub(r"^第[0-9]+节 ", "", str(exc)) in (
            "章节数不符",
            "章节错序或为空",
            "引用编号超出本次材料",
            "段落重复引用同一编号",
            "正文含编号、链接或不允许的格式",
            "综合推断缺少另一篇证据",
            "证据缺口格式无效",
            "未覆盖全部论文",
            "材料摘要变化",
        ):
            raise ModelError(
                "structure", str(exc) + "，请单节重新预览 · " + rid
            ) from None
        raise ModelError(
            "structure", "材料变化或稿件未通过引用校验，原稿已保留"
        ) from None
