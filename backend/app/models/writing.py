from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.reader import ownership


class Owned(Base):
    __abstract__ = True
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))


class Topic(Owned):
    __tablename__ = "note_topics"
    __table_args__ = (UniqueConstraint("user_id", "name"), {"mysql_charset": "utf8mb4"})
    name: Mapped[str] = mapped_column(String(64))


class Source(Base):
    __tablename__ = "research_sources"
    __table_args__ = (
        ownership(),
        Index("ix_source_paper", "user_id", "paper_id"),
        {"mysql_charset": "utf8mb4"},
    )
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    kind: Mapped[str] = mapped_column(String(16))
    parent: Mapped[int]
    code: Mapped[str] = mapped_column(String(40))
    locator: Mapped[dict] = mapped_column(JSON)


class Note(Owned):
    __tablename__ = "research_notes"
    __table_args__ = (
        Index("ix_notes_recent", "user_id", "deleted", "updated_at", "id"),
        {"mysql_charset": "utf8mb4"},
    )
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    edited: Mapped[bool]
    favorite: Mapped[bool]
    deleted: Mapped[bool]
    tags: Mapped[list] = mapped_column(JSON)
    refs: Mapped[list] = mapped_column(JSON)
    topic: Mapped[int | None] = mapped_column(
        ForeignKey("note_topics.id", ondelete="SET NULL")
    )
    revision: Mapped[int]


class Draft(Owned):
    __tablename__ = "syntheses"
    __table_args__ = (
        Index("ix_writing_recent", "user_id", "updated_at"),
        {"mysql_charset": "utf8mb4"},
    )
    revision: Mapped[int]
    title: Mapped[str] = mapped_column(String(150))
    state: Mapped[str] = mapped_column(String(16))
    ticket: Mapped[str | None] = mapped_column(String(32), unique=True)
    expires: Mapped[datetime | None]
    offer: Mapped[dict | None] = mapped_column(JSON)
    request_id: Mapped[str | None] = mapped_column(String(32), unique=True)


class Version(Base):
    __tablename__ = "synthesis_versions"
    __table_args__ = ({"mysql_charset": "utf8mb4"},)
    draft_id: Mapped[int] = mapped_column(
        ForeignKey("syntheses.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    content: Mapped[dict] = mapped_column(JSON)
