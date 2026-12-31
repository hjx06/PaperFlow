"""管理操作留痕，不保留账号正文。"""

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.create_table(
        "admin_events",
        sa.Column("request_id", sa.String(32), primary_key=True),
        sa.Column("actor", sa.Integer, nullable=False),
        sa.Column("target", sa.BigInteger, nullable=False),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("result", sa.String(12), nullable=False),
        sa.Column("error", sa.String(16)),
        *(
            sa.Column(k, sa.DateTime, nullable=False, server_default=sa.func.now())
            for k in ("created_at", "updated_at")
        ),
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_events_time", "admin_events", ["created_at", "request_id"])


def downgrade() -> None:
    op.drop_table("admin_events")
