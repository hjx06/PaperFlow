import hashlib
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from uuid import uuid4

import pymupdf
from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import ROOT, settings
from app.models.library import Paper
from app.repositories.library import lock_owner
from app.utils.paths import safe_path

# MuPDF 使用进程级状态，同一进程的解析串行执行，流式落盘和散列可并行。
parse_lock = Lock()


class Duplicate(Exception):
    def __init__(self, row: Paper) -> None:
        self.paper_id = row.id
        self.trash = row.deleted_at is not None


def paper_path(uid: int, key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}\.pdf", key):
        raise ValueError("无效存储标识")
    root = (ROOT / settings.storage_dir).resolve()
    relative = f"papers/{uid}/{key}"
    path = safe_path(root, relative)
    if path != root / relative:
        raise ValueError("文件路径无效")
    return path


def inspect(path: Path, filename: str) -> tuple[str, str | None, int]:
    """只读取嵌入的题名、作者和页数，保留未知字段供作者手工核对。"""
    with path.open("rb") as stream:
        if not stream.read(8).startswith(b"%PDF-"):
            raise HTTPException(422, "文件内容不是 PDF")
    try:
        # 已完成字节上限检查。使用内存流避免损坏文件的异常栈在 Windows 上持有文件句柄。
        with parse_lock, pymupdf.open(stream=path.read_bytes(), filetype="pdf") as doc:
            if doc.needs_pass:
                raise HTTPException(422, "请先解除 PDF 打开密码")
            if not doc.is_pdf or doc.page_count < 1:
                raise HTTPException(422, "PDF 没有有效页面")
            doc.load_page(0)
            meta = doc.metadata or {}
            title = (meta.get("title") or "").strip()
            if (
                not title
                or title.lower()
                in {
                    "untitled",
                    "无标题",
                    "unknown",
                    "document",
                    "microsoft word",
                    "none",
                }
                or not any(c.isalnum() for c in title)
                or "\ufffd" in title
            ):
                title = Path(filename).stem.strip() or "未命名文献"
            return (
                title[:512],
                (meta.get("author") or "").strip()[:1024] or None,
                doc.page_count,
            )
    except (RuntimeError, ValueError, IndexError, pymupdf.FileDataError) as exc:
        raise HTTPException(422, "PDF 已损坏或无法解析") from exc


def stage(
    file: UploadFile, filename: str
) -> tuple[Path, int, str, tuple[str, str | None, int]]:
    temp = safe_path(ROOT / settings.storage_dir, "temp")
    temp.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    tmp = NamedTemporaryFile(dir=temp, suffix=".pdf", delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_file_mb * 1024 * 1024:
                    raise HTTPException(
                        413, f"单个文件不能超过 {settings.max_file_mb} MB"
                    )
                digest.update(chunk)
                tmp.write(chunk)
        if not size:
            raise HTTPException(422, "不能上传空文件")
        return path, size, digest.hexdigest(), inspect(path, filename)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


async def save(db: AsyncSession, uid: int, file: UploadFile) -> Paper:
    filename = (file.filename or "").strip()
    if (
        not filename.lower().endswith(".pdf")
        or not filename[:-4].strip()
        or len(filename) > 255
        or re.search(r'[\\/:*?"<>|\x00-\x1f]', filename)
    ):
        raise HTTPException(422, "请选择文件名有效的 .pdf 文件")
    try:
        tmp, size, digest, (title, authors, pages) = await run_in_threadpool(
            stage, file, filename
        )
        try:
            await lock_owner(db, uid)
            lookup = (
                select(Paper)
                .where(Paper.user_id == uid, Paper.sha256 == digest)
                .with_for_update()
            )
            previous = await db.scalar(lookup)
            if previous:
                raise Duplicate(previous)
            key = uuid4().hex + ".pdf"
            record = Paper(
                user_id=uid,
                filename=filename,
                storage_key=key,
                sha256=digest,
                size=size,
                pages=pages,
                title=title,
                authors=authors,
            )
            # 唯一约束作为最终防线。保存点失败只回滚新记录，仍可查询冲突对象。
            try:
                async with db.begin_nested():
                    db.add(record)
                    await db.flush()
            except IntegrityError:
                previous = await db.scalar(lookup)
                if previous:
                    raise Duplicate(previous) from None
                raise
            dest = paper_path(uid, key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            # 两个目录均在 storage 下。先原子建立只属于本次请求的硬链接，禁止覆盖。
            await run_in_threadpool(dest.hardlink_to, tmp)
            db.info["new_paper"] = dest
            await db.refresh(record)
            return record
        finally:
            tmp.unlink(missing_ok=True)
    except OSError as exc:
        raise HTTPException(503, "PDF 保存失败，请检查存储空间和目录权限") from exc


def original(row: Paper) -> FileResponse:
    path = paper_path(row.user_id, row.storage_key)
    if not path.is_file():
        raise HTTPException(404, "原文件缺失，请联系管理员检查存储")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=row.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
