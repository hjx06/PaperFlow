"""从本次授权的数据构造原生文档，不落盘。"""

import re
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.metrics import FIELDS
from app.services.review_plan import body_length
from app.services.synthesis import risk


def clean(s: object) -> str:
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s))
    return re.sub(
        r"(?i)(?:[a-z]:[\\/]|file://|bearer\s+|sk-[a-z0-9]{8}|(?:api[_-]?key|token)\s*[:=]\s*)\S+",
        "（已隐藏）",
        t,
    )


def reference(s: dict, info: dict | None = None) -> str:
    info = info or {}
    s = {**s, **{k: v for k, v in info.items() if v}}
    category = s.get("category", "Z")
    title = s["title"] + "[" + category + "]"
    venue = s.get("venue") or ""
    if category == "C" and venue:
        title += "//" + venue
        venue = ""
    publication = ", ".join(
        str(x) for x in [venue, s.get("year"), s.get("volume")] if x
    )
    if s.get("issue"):
        publication += "(" + s["issue"] + ")"
    if s.get("pages"):
        publication += ": " + s["pages"]
    authors = [a.strip() for a in (s.get("authors") or "").split(";") if a.strip()]
    author = ", ".join(authors[:3]) + (", et al" if len(authors) > 3 else "")
    return ". ".join(
        str(x)
        for x in [
            author,
            title,
            publication,
            "DOI: " + s["doi"] if s["doi"] else "",
            "题录待补"
            if category == "Z" or not all(s[k] for k in ["authors", "venue", "year"])
            else "",
        ]
        if x
    )


def content(data: dict) -> tuple:
    src = data["sources"]
    books = {}
    lines = []
    checks = []
    review = {}

    def write(label: str, text: str, refs: list, status: str) -> None:
        cite = []
        for k in refs:
            s = src.get(k)
            if not s:
                cite.append("来源失效")
                continue
            num = books.setdefault(s["paper_id"], (len(books) + 1, s))[0]
            tag = f"[{num}] p.{s['page']}"
            if tag not in cite:
                cite.append(tag)
            checks.append(
                [label, s["title"], tag, " ".join(s["text"].split())[:170], status]
            )
        if "doc" in data:
            if "来源失效" in cite:
                status = "来源失效 · " + status
            if status != "经人工核对":
                review.setdefault(status, []).append(label)
            lines.append(
                (
                    0,
                    text.strip()
                    + (" " + " ".join(dict.fromkeys(cite)) if cite else ""),
                )
            )
        else:
            lines.append((0, text + " " + " ".join(cite) + " 【" + status + "】"))

    if "doc" in data:
        doc = data["doc"]
        lines.append((1, doc["title"] + "（草稿）"))
        size = sum(
            body_length(p["text"], doc.get("language", "中文"))
            for sec in doc["sections"]
            for p in sec["paragraphs"]
            if p.get("kind") != "待考证"
        )
        target = doc.get("target")
        if target:
            unit = "词" if doc.get("language") == "English" else "字"
            basis = "按单词计数" if unit == "词" else "按非空白字符计数"
            difference = size - target
            reason = "，请核对篇幅" if abs(difference) > target * 0.15 else ""
            review[
                f"正文 {size} {unit}，目标 {target} {unit}（{difference:+d}）{reason}。{basis}，不含标题、引用标识和待考证问题。"
            ] = ["全文"]

        for i, sec in enumerate(doc["sections"], 1):
            lines.append((2, sec["title"]))
            for j, p in enumerate(sec["paragraphs"], 1):
                if p.get("kind") == "待考证":
                    review.setdefault("待考证 · " + p["text"], []).append(f"{i}.{j}")
                    continue
                warning = risk(p["text"])
                if p.get("kind", "").endswith("推断"):
                    warning = p["kind"] + (" · " + warning if warning else "")
                write(
                    f"{i}.{j}",
                    p["text"],
                    p["refs"],
                    p["status"] + (" · " + warning if warning else ""),
                )
    else:
        lines.append((1, "科研笔记"))
        for n in data["notes"]:
            lines.append((2, n["title"]))
            lines.append((0, "标签　" + "、".join(n["tags"])))
            for k in n["refs"]:
                write(
                    n["title"], src.get(k, {}).get("text", "来源失效"), [k], "原文摘录"
                )
            if n["summary"]:
                write(
                    n["title"],
                    n["summary"],
                    n["refs"],
                    "已修改，需复核" if n["edited"] else "归纳待复核",
                )
            if n["body"]:
                lines.append((0, "我的理解　" + n["body"]))
    if books:
        lines.append((2, "参考文献"))
        for num, s in books.values():
            lines.append(
                (
                    0,
                    f"[{num}] "
                    + reference(
                        s,
                        data.get("doc", {})
                        .get("bibliography", {})
                        .get(str(s["paper_id"])),
                    ),
                )
            )
    if review:
        lines.append((2, "核对说明"))
        for status, labels in review.items():
            lines.append(
                (
                    0,
                    status
                    if labels == ["全文"]
                    else status + "　" + "、".join(labels) + "（章.段）",
                )
            )
    return lines, checks


def word(lines: list, checks: list) -> bytes:
    d = Document()
    sec = d.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.3)
    style = d.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    style.paragraph_format.line_spacing = 1.48
    style.paragraph_format.space_after = Pt(5)
    style.paragraph_format.widow_control = True
    sec.top_margin = sec.bottom_margin = Cm(2.1)
    for lvl, sz in [(1, 19), (2, 14)]:
        h = d.styles[f"Heading {lvl}"]
        h.font.name = "Georgia"
        h.font.size = Pt(sz)
        h.font.color.rgb = RGBColor.from_string("202527")
        h._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        h.paragraph_format.space_before = Pt(10 if lvl == 2 else 0)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
    header = sec.header.paragraphs[0].add_run(
        "PaperFlow     /     "
        + ("文献综述" if lines[0][1].endswith("（草稿）") else "科研笔记")
    )
    header.font.size = Pt(9)
    header.font.color.rgb = RGBColor.from_string("526866")
    footer = sec.footer.paragraphs[0]
    footer.alignment = 1
    f = OxmlElement("w:fldSimple")
    f.set(qn("w:instr"), "PAGE")
    footer._p.append(f)
    back = False
    for level, t in lines:
        if level:
            back = t in ("参考文献", "核对说明")
            h = d.add_heading(clean(t), level)
            if level == 1:
                h.alignment = 1
        else:
            p = d.add_paragraph()
            p.alignment = 3 if not back else 0
            if back:
                p.add_run(clean(t)).font.size = Pt(10)
                if t.startswith("["):
                    p.paragraph_format.left_indent = Cm(0.65)
                    p.paragraph_format.first_line_indent = Cm(-0.65)
            else:
                p.paragraph_format.first_line_indent = Pt(24)
                for part in re.split(r"(\[\d+\] p\.\d+)", clean(t)):
                    run = p.add_run(part)
                    if re.fullmatch(r"\[\d+\] p\.\d+", part):
                        run.font.color.rgb = RGBColor.from_string("305975")
                        run.text = part.replace(" ", "\u00a0")
                        run.font.size = Pt(9)
    if checks:
        d.add_heading("来源核对表", 2)
        table = d.add_table(rows=0, cols=5)
        table.style = "Table Grid"
        table.autofit = False
        for col, w in zip(table.columns, [1.4, 3.7, 1.9, 6.4, 3.0], strict=True):
            col.width = Cm(w)
        for i, row in enumerate([["段落", "文献", "定位", "短摘录", "核验"]] + checks):
            tr = table.add_row()
            pr = tr._tr.get_or_add_trPr()
            if not i:
                pr.append(OxmlElement("w:tblHeader"))
            pr.append(OxmlElement("w:cantSplit"))
            for c, val in zip(tr.cells, row, strict=True):
                para = c.paragraphs[0]
                para.paragraph_format.line_spacing = 1.12
                para.paragraph_format.space_before = Pt(2)
                para.paragraph_format.space_after = Pt(2)
                if not i:
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:fill"), "E1ECE8")
                    c._tc.get_or_add_tcPr().append(shade)
                    para.paragraph_format.keep_with_next = True
                r = para.add_run(clean(val)[:220])
                r.font.size = Pt(9)
                r.bold = i == 0
        tail = d.add_paragraph()
        tail.paragraph_format.line_spacing = Pt(1)
        tail.paragraph_format.space_after = Pt(0)
        tail.add_run(" ").font.size = Pt(1)
    stream = BytesIO()
    d.save(stream)
    return stream.getvalue()


def sheets(data: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)

    def add(title: str, headers: list, rows: list) -> None:
        ws = wb.create_sheet(title)
        ws.freeze_panes = "B2"
        for i, row in enumerate([headers] + rows, 1):
            height = 24
            for j, val in enumerate(row, 1):
                w = (
                    34
                    if headers[j - 1]
                    in ("题名", "原文", "原因", "我的理解", "归纳", "正文", "条件")
                    else 18
                )
                if headers[j - 1] == "正文":
                    w = 105
                elif headers[j - 1] == "原文":
                    w = 88
                elif headers[j - 1] == "条件":
                    w = 40
                elif title == "实验数据" and j > 1:
                    w = 14
                if i == 1:
                    ws.column_dimensions[get_column_letter(j)].width = w
                c = ws.cell(i, j)
                if val is not None:
                    t = clean(val)
                    c.value = t
                    c.data_type = "s"
                    height = max(
                        height,
                        18
                        * (
                            1
                            + sum((2 if ord(ch) > 127 else 1) for ch in t)
                            // max(1, w - 3)
                            + t.count("\n")
                        ),
                    )
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if i == 1:
                    c.font = Font(color="FFFFFF", bold=True)
                    c.fill = PatternFill("solid", fgColor="25574D")
            ws.row_dimensions[i].height = min(390, height)
        ws.auto_filter.ref = ws.dimensions
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.paperSize = (
            ws.PAPERSIZE_A3 if title == "实验数据" else ws.PAPERSIZE_A4
        )
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.print_title_rows = "1:1"
        ws.print_options.horizontalCentered = True

    if "comparison" in data:
        obj = data["comparison"]
        rows = []
        for c in obj["columns"]:
            for r in c["rows"]:
                rows.append(
                    [
                        c["title"],
                        r["id"],
                        r["method"],
                        r["value"],
                        r["unit"],
                        r["number"],
                        r["normalized_unit"],
                        "待核实" if r["pending"] else "原文字段匹配",
                        "、".join(
                            k + " p." + str(c["sources"][k]["page"]) for k in r["refs"]
                        ),
                        r["metric"],
                        "；".join(
                            label + " " + r[k]
                            for k, label in FIELDS.items()
                            if r.get(k) and k not in ("unit", "metric")
                        ),
                    ]
                )
            if not c["rows"]:
                rows.append(
                    [
                        c["title"],
                        c["letter"],
                        "来源失效" if c["stale"] else "摘录未覆盖",
                    ]
                )
        add(
            "实验数据",
            [
                "题名",
                "实验行",
                "方法",
                "原值",
                "原单位",
                "规范值",
                "规范单位",
                "状态",
                "来源",
                "指标",
                "条件",
            ],
            rows,
        )
        rows = []
        for p in obj["pairs"]:
            a, b = p["left"], p["right"]
            base = data["base"]
            delta = (
                p.get("delta")
                if a[0] == base
                else p.get("reverse")
                if b[0] == base
                else None
            )
            rows.append([a, b, p["state"], p["reason"], base, delta, p.get("unit")])
        add(
            "条件判定",
            ["实验一", "实验二", "可比性", "原因", "基准", "当前减基准", "单位"],
            rows,
        )
        data["sources"] = {
            k: dict(**s, title=c["title"])
            for c in obj["columns"]
            for k, s in c["sources"].items()
        }
    if "notes" in data:
        add(
            "笔记清单",
            ["题名", "标签", "我的理解", "归纳", "状态", "来源"],
            [
                [
                    n["title"],
                    "、".join(n["tags"]),
                    n["body"],
                    n["summary"],
                    "失效" if n["stale"] else "待核实",
                    " ".join(n["refs"]),
                ]
                for n in data["notes"]
            ],
        )
    if "doc" in data:
        add("综述草稿", ["层级", "正文"], content(data)[0])
    add(
        "来源明细",
        ["证据", "题名", "物理页", "章节", "原文"],
        [
            [k, s["title"], s["page"], s.get("section") or s.get("group"), s["text"]]
            for k, s in data["sources"].items()
        ],
    )
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


def export(fmt: str, data: dict, appendix: bool) -> Response:
    if fmt == "xlsx":
        raw = sheets(data)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        lines, checks = content(data)
        if fmt == "docx":
            raw = word(lines, checks if appendix else [])
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        else:
            raw = "\n\n".join(
                "#" * n
                + (" " if n else "")
                + re.sub(
                    r"([\\\[\]*_<>#|~\x60!()&+-])", r"\\\1", clean(t).replace("\n", " ")
                )
                for n, t in lines
            ).encode()
            mime = "text/markdown"
    return Response(
        raw,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="PaperFlow.{fmt}"',
            "Cache-Control": "no-store",
        },
    )
