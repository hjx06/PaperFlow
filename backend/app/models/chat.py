from datetime import datetime

from sqlalchemy import (
    JSON,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Chat(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "id"),
        Index("ix_chat_recent", "user_id", "updated_at"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(100))
    scope: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(12))


class Message(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "chat_id"],
            ["chat_sessions.user_id", "chat_sessions.id"],
            ondelete="CASCADE",
        ),
        Index("ix_chat_order", "user_id", "chat_id", "id"),
        {"mysql_charset": "utf8mb4"},
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    chat_id: Mapped[int]
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16))
    context: Mapped[dict] = mapped_column(JSON)
    ticket: Mapped[str | None] = mapped_column(String(32), unique=True)
    expires: Mapped[datetime | None]
    request_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_call_logs.request_id", ondelete="SET NULL"), unique=True
    )
    warning: Mapped[str | None] = mapped_column(String(200))


class Citation(Base):
    __tablename__ = "message_citations"
    __table_args__ = ({"mysql_charset": "utf8mb4"},)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int]
    chunk_id: Mapped[str] = mapped_column(String(32))
    version: Mapped[int]
    page: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))
