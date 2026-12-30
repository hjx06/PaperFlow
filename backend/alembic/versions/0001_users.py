"""用户及个人偏好"""

import sqlalchemy as sa

from alembic import op

revision = "0001"
down_revision = None


def timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("nickname", sa.String(64)),
        sa.Column("avatar", sa.String(512)),
        sa.Column("role", sa.String(24), nullable=False, server_default="user"),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        *timestamps(),
        mysql_charset="utf8mb4",
    )
    op.create_table(
        "user_settings",
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("theme", sa.String(16), nullable=False, server_default="light"),
        sa.Column("language", sa.String(16), nullable=False, server_default="zh-CN"),
        *timestamps(),
        mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    op.drop_table("user_settings")
    op.drop_table("users")
