from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import ROOT, settings
from app.models.user import User
from app.utils.paths import safe_path

LIMIT = 3 * 1024 * 1024


def path(name: str) -> Path:
    return safe_path(ROOT / settings.storage_dir / "avatars", name)


def encode(raw: bytes) -> bytes:
    """先看文件头和像素尺寸，再解码首帧。重新编码只保留像素，丢弃原始元数据。"""
    if len(raw) > LIMIT:
        raise HTTPException(413, "头像不能超过 3 MB")
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            if max(image.size) > 4096 or getattr(image, "is_animated", False):
                raise HTTPException(422, "请上传宽高不超过 4096 像素的静态图片")
            image.load()
            picture = ImageOps.fit(
                ImageOps.exif_transpose(image).convert("RGBA"), (256, 256)
            )
            picture.info.clear()
            out = BytesIO()
            picture.save(out, "WEBP", quality=88)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "请选择有效的 JPG、PNG 或 WebP 图片") from None


async def replace(db: AsyncSession, user: User, raw: bytes | None) -> None:
    content = await run_in_threadpool(encode, raw) if raw is not None else None
    await db.refresh(user, with_for_update=True)
    if user.avatar:
        db.info["old_avatar"] = path(user.avatar)
    user.avatar = None
    if content:
        user.avatar = uuid4().hex + ".webp"
        dest = path(user.avatar)
        db.info["new_avatar"] = dest
        await run_in_threadpool(dest.write_bytes, content)
    await db.flush()
