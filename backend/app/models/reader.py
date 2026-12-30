from datetime import datetime

from sqlalchemy import JSON, ForeignKeyConstraint, Index, String, Text
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def ownership() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["user_id", "paper_id"], ["papers.user_id", "papers.id"], ondelete="CASCADE"
    )


class Reading(Base):
    __tablename__ = "reading_progress"
    __table_args__ = (
        ownership(),
        Index("ix_recent_reading", "user_id", "last_read", "paper_id"),
        {"mysql_charset": "utf8mb4"},
    )
    user_id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(primary_key=True)
    page: Mapped[int]
    position: Mapped[float]
    mode: Mapped[str] = mapped_column(String(10))
    zoom: Mapped[float]
    rotation: Mapped[int]
    last_read: Mapped[datetime] = mapped_column(DATETIME(fsp=6))


class Annotation(Base):
    __tablename__ = "annotations"
    __table_args__ = (
        ownership(),
        Index("ix_annotation_page", "user_id", "paper_id", "page", "id"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    page: Mapped[int]
    rects: Mapped[list[list[float]]] = mapped_column(JSON)
    quote: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(12))
