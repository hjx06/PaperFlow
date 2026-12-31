from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, String
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Call(Base):
    __tablename__ = "ai_call_logs"
    __table_args__ = (
        Index("ix_ai_owner_time", "user_id", "started_at"),
        Index("ix_ai_time", "started_at"),
        Index("ix_ai_state_time", "status", "started_at"),
        {"mysql_charset": "utf8mb4"},
    )
    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(16))
    requested_model: Mapped[str] = mapped_column(String(96))
    model: Mapped[str | None] = mapped_column(String(96))
    started_at: Mapped[datetime] = mapped_column(DATETIME(fsp=6))
    ended_at: Mapped[datetime | None] = mapped_column(DATETIME(fsp=6))
    first_ms: Mapped[int | None]
    elapsed_ms: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    total_tokens: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(16))
    error: Mapped[str | None] = mapped_column(String(32))


class Event(Base):
    __tablename__ = "admin_events"
    __table_args__ = (
        Index("ix_events_time", "created_at", "request_id"),
        {"mysql_charset": "utf8mb4"},
    )
    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    actor: Mapped[int]
    target: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(12))
    result: Mapped[str] = mapped_column(String(12))
    error: Mapped[str | None] = mapped_column(String(16))
