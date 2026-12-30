"""个人资料、偏好及可撤销会话。"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.add_column("users", sa.Column("bio", sa.String(300)))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime()))
    op.add_column(
        "user_settings",
        sa.Column("compact", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("digest", sa.String(64), unique=True, nullable=False),
        sa.Column("remember", sa.Boolean, nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime()),
        *[
            sa.Column(key, sa.DateTime(), server_default=sa.func.now(), nullable=False)
            for key in ("created_at", "updated_at", "last_used_at")
        ],
        mysql_charset="utf8mb4",
    )
    op.create_index("ix_session_owner", "user_sessions", ["user_id", "revoked_at"])
    op.create_index("ix_session_expiry", "user_sessions", ["expires_at"])


def downgrade() -> None:
    op.drop_table("user_sessions")
    op.drop_column("user_settings", "compact")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "bio")
