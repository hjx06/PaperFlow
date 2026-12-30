"""用复合外键把用户归属作为数据库约束的一部分。"""

from datetime import datetime

from sqlalchemy import (
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NamedGroup(Base):
    __abstract__ = True
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(64))


class Folder(NamedGroup):
    __tablename__ = "folders"
    __table_args__ = (
        UniqueConstraint("user_id", "name"),
        UniqueConstraint("user_id", "id"),
        {"mysql_charset": "utf8mb4"},
    )


class Tag(NamedGroup):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("user_id", "name"),
        UniqueConstraint("user_id", "id"),
        {"mysql_charset": "utf8mb4"},
    )


class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = (
        UniqueConstraint("user_id", "sha256", name="uq_paper_content"),
        UniqueConstraint("user_id", "id"),
        ForeignKeyConstraint(
            ["user_id", "folder_id"], ["folders.user_id", "folders.id"]
        ),
        Index("ix_library_updated", "user_id", "deleted_at", "updated_at", "id"),
        Index("ix_library_folder", "user_id", "folder_id", "deleted_at"),
        Index("ix_library_star", "user_id", "deleted_at", "favorite"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    folder_id: Mapped[int | None]
    title: Mapped[str] = mapped_column(String(512))
    authors: Mapped[str | None] = mapped_column(String(1024))
    year: Mapped[int | None]
    venue: Mapped[str | None] = mapped_column(String(512))
    doi: Mapped[str | None] = mapped_column(String(255))
    abstract: Mapped[str | None] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(36))
    size: Mapped[int]
    pages: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    favorite: Mapped[bool] = mapped_column(server_default=false())
    deleted_at: Mapped[datetime | None]


class PaperTag(Base):
    __tablename__ = "paper_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "paper_id"], ["papers.user_id", "papers.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["user_id", "tag_id"], ["tags.user_id", "tags.id"], ondelete="CASCADE"
        ),
        Index("ix_tag_papers", "user_id", "tag_id", "paper_id"),
        {"mysql_charset": "utf8mb4"},
    )
    user_id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(primary_key=True)
    tag_id: Mapped[int] = mapped_column(primary_key=True)
