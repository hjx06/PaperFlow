from datetime import datetime

from sqlalchemy import JSON, ForeignKeyConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.reader import ownership


class Job(Base):
    __tablename__ = "index_jobs"
    __table_args__ = (
        ownership(),
        UniqueConstraint("user_id", "paper_id", "id"),
        Index("ix_jobs_state", "status", "id"),
        Index("ix_jobs_active", "user_id", "active", "paper_id"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    sha: Mapped[str] = mapped_column(String(64))
    strategy: Mapped[str] = mapped_column(String(96))
    model: Mapped[str] = mapped_column(String(128))
    dimension: Mapped[int] = mapped_column(default=1024)
    metric: Mapped[str] = mapped_column(String(16), default="cosine")
    status: Mapped[str] = mapped_column(String(24), default="queued")
    active: Mapped[bool] = mapped_column(default=False)
    cleanup: Mapped[bool] = mapped_column(default=False)
    done: Mapped[int] = mapped_column(default=0)
    total: Mapped[int] = mapped_column(default=0)
    skipped: Mapped[int] = mapped_column(default=0)
    chunks: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(160))
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]


class Chunk(Base):
    __tablename__ = "paper_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "paper_id", "version"],
            ["index_jobs.user_id", "index_jobs.paper_id", "index_jobs.id"],
            ondelete="CASCADE",
        ),
        Index("ix_chunks_version", "user_id", "paper_id", "version", "page", "ordinal"),
        Index("ix_chunks_job", "version"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    version: Mapped[int]
    page: Mapped[int]
    ordinal: Mapped[int]
    section: Mapped[str | None] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str] = mapped_column(Text)
    mapping: Mapped[list] = mapped_column(JSON)
