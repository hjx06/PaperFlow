"""ai_calls

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-31 08:01:19.974895

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "ai_call_logs",
        sa.Column("request_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("requested_model", sa.String(length=96), nullable=False),
        sa.Column("model", sa.String(length=96), nullable=True),
        sa.Column("started_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("ended_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("first_ms", sa.Integer(), nullable=True),
        sa.Column("elapsed_ms", sa.Integer(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.String(length=32), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("request_id"),
        mysql_charset="utf8mb4",
    )
    op.create_index(
        "ix_ai_owner_time", "ai_call_logs", ["user_id", "started_at"], unique=False
    )
    op.create_index(
        "ix_ai_state_time", "ai_call_logs", ["status", "started_at"], unique=False
    )
    op.create_index("ix_ai_time", "ai_call_logs", ["started_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("ai_call_logs")
