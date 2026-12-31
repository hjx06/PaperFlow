from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.reader import ownership


class Review(Base):
    """一个版本共享归属、证据目录和唯一导图。准备中不保存原文。"""

    __tablename__ = "paper_reviews"
    __table_args__ = (
        ownership(),
        Index("ix_review_history", "user_id", "paper_id", "id"),
        Index("ix_review_expiry", "state", "expires"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    version: Mapped[int]
    schema_version: Mapped[int] = mapped_column(default=1)
    state: Mapped[str] = mapped_column(String(16))
    ticket: Mapped[str | None] = mapped_column(String(32), unique=True)
    expires: Mapped[datetime | None]
    request_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_call_logs.request_id", ondelete="SET NULL"), unique=True
    )
    model: Mapped[str | None] = mapped_column(String(96))
    sources: Mapped[list] = mapped_column(JSON)
    coverage: Mapped[dict] = mapped_column(JSON)
    report: Mapped[dict | None] = mapped_column(JSON)
    tree: Mapped[list | None] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    error: Mapped[str | None] = mapped_column(String(160))
