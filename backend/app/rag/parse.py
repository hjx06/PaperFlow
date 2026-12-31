"""只处理本地 PDF。行框在提取时即转换为未旋转 PDF 用户坐标。"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz

from app.core.config import settings
from app.services.pdf_store import parse_lock

Box = tuple[float, float, float, float]


@dataclass
class Line:
    raw: str
    box: Box
    x: float
    y: float
    right: float
    bottom: float
    margin: str = ""
    column: int = 0


def pdf_box(page: fitz.Page, box: Box) -> Box:
    # 旋转页的 MuPDF transformation_matrix 会忽略 CropBox 偏移。
    # 仅在内存副本上临时归零 Rotate，读取原矩阵后还原。
    angle = page.rotation
    if angle:
        page.set_rotation(0)
    try:
        rect = fitz.Rect(box) * ~page.transformation_matrix
        return tuple(round(v, 3) for v in rect)  # type: ignore[return-value]
    finally:
        if angle:
            page.set_rotation(angle)


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).replace("\u00ad", "").split())


def read_page(path: Path, n: int) -> list[Line]:
    with parse_lock, fitz.open(path) as doc:
        p = doc[n]
        if p.rotation:
            p.set_rotation(0)
        w, h = p.rect.width, p.rect.height
        lines = []
        blocks = p.get_text(
            "rawdict", flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES
        )["blocks"]
        for block in blocks:
            for line in block.get("lines", []):
                chars = [c for s in line["spans"] for c in s["chars"]]
                for i in range(0, len(chars), 100):
                    group = chars[i : i + 100]
                    raw = "".join(c["c"] for c in group).strip()
                    if not normalize(raw):
                        continue
                    r = fitz.Rect(group[0]["bbox"])
                    for c in group[1:]:
                        r.include_rect(c["bbox"])
                    margin = (
                        re.sub(r"\d+", "#", normalize(raw))
                        if r.y1 < h * 0.085 or r.y0 > h * 0.92
                        else ""
                    )
                    lines.append(Line(raw, pdf_box(p, tuple(r)), *r, margin))
    # 整宽行分隔上下两个版心区域。左右都有多行且存在中缝时按列读。
    lines.sort(key=lambda a: (a.y, a.x))
    result: list[Line] = []
    region: list[Line] = []

    def flush() -> None:
        left = [a for a in region if a.right <= w * 0.51]
        right = [a for a in region if a.x >= w * 0.49 and a not in left]
        if min(len(left), len(right)) >= 2 and max(a.right for a in left) < min(
            a.x for a in right
        ):
            for a in right:
                a.column = 1
            result.extend(left + right)
        else:
            result.extend(region)
        region.clear()

    for a in lines:
        if a.x < w * 0.49 and a.right > w * 0.51:
            flush()
            result.append(a)
        else:
            region.append(a)
    flush()
    return result


def headers(pages: list[list[Line]]) -> set[str]:
    seen = Counter(k for page in pages for k in {a.margin for a in page if a.margin})
    return {k for k, v in seen.items() if v >= max(3, len(pages) * 0.6)}


def units(s: str) -> int:
    return len(re.findall(r"[a-zA-Z0-9]{1,4}|[^\sA-Za-z0-9]", s))


def excerpt(lines: list[Line], section: str | None) -> dict:
    text = normalized = ""
    mapping = []
    for a in lines:
        part = normalize(a.raw)
        if normalized:
            if re.search(r"[A-Za-z]-$", normalized) and re.match("[a-z]", part):
                normalized = normalized[:-1]
                mapping[-1][1] -= 1
            elif not (
                re.search("[\u3400-\u9fff]$", normalized)
                and re.match("[\u3400-\u9fff]", part)
            ):
                normalized += " "
            text += "\n"
        mapping.append(
            [
                len(normalized),
                len(normalized) + len(part),
                len(text),
                len(text) + len(a.raw),
                a.box,
            ]
        )
        text += a.raw
        normalized += part
    return {
        "text": text,
        "normalized": normalized,
        "mapping": mapping,
        "section": section,
    }


def chunks(lines: list[Line], skip: set[str]) -> list[dict]:
    out = []
    buf: list[Line] = []
    section = None
    size = 0

    def finish(overlap: bool = False) -> None:
        nonlocal size
        if buf:
            out.append(excerpt(buf, section))
        size = 0
        tail = []
        if overlap:
            for a in reversed(buf):
                cost = units(a.raw)
                if size + cost > settings.chunk_overlap:
                    break
                tail.append(a)
                size += cost
        buf[:] = tail[::-1]

    for a in lines:
        if a.margin in skip:
            continue
        heading = bool(
            len(a.raw) < 80
            and re.match(
                r"^(?:\d+(?:\.\d+)*\.?\s+[^\d]|第[一二三四五六七八九十\d]+[章节]|Abstract$|摘要$|References$)",
                a.raw,
                re.I,
            )
        )
        cost = units(a.raw)
        if buf:
            last = buf[-1]
            gap = a.y - last.bottom
            if (
                heading
                or last.column != a.column
                or gap > max(10, (last.bottom - last.y) * 0.85)
            ):
                finish()
            elif size + cost > settings.chunk_size or (
                size >= settings.chunk_size * 0.85
                and re.search(r"[。！？.!?]$", last.raw)
            ):
                finish(True)
                if size + cost > settings.chunk_size:
                    buf.clear()
                    size = 0
        if heading:
            section = a.raw
        buf.append(a)
        size += cost
    finish()
    return out
