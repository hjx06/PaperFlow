from datetime import datetime

from sqlalchemy import (
    JSON,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.reader import ownership


class Run(Base):
    __tablename__ = "comparison_runs"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        Index("ix_comparison_history", "user_id", "updated_at", "id"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    question: Mapped[str] = mapped_column(String(300))
    dimensions: Mapped[list] = mapped_column(JSON)
    size: Mapped[int]
    state: Mapped[str] = mapped_column(String(16), default="local")
    ticket: Mapped[str | None] = mapped_column(String(32), unique=True)
    expires: Mapped[datetime | None]
    offer: Mapped[dict | None] = mapped_column(JSON)
    request_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_call_logs.request_id", ondelete="SET NULL"), unique=True
    )


class Member(Base):
    """来源在成员内按稳定序号索引，只存定位元数据。论文物理删除时一并移除该列的分析。"""

    __tablename__ = "comparison_members"
    __table_args__ = (
        ownership(),
        Index("ix_member_owner_run", "user_id", "run_id"),
        ForeignKeyConstraint(
            ["user_id", "run_id"],
            ["comparison_runs.user_id", "comparison_runs.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("run_id", "paper_id"),
        {"mysql_charset": "utf8mb4"},
    )
    run_id: Mapped[int] = mapped_column(primary_key=True)
    letter: Mapped[str] = mapped_column(String(1), primary_key=True)
    user_id: Mapped[int]
    paper_id: Mapped[int]
    review_id: Mapped[int | None]
    version: Mapped[int]
    mode: Mapped[str] = mapped_column(String(12))
    sources: Mapped[list] = mapped_column(JSON)
    analysis: Mapped[list | None] = mapped_column(JSON)
