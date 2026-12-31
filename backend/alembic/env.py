import asyncio

from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.core.config import settings
from app.models import ai, chat, comparison, library, reader, retrieval, review, writing  # noqa: F401  注册文献表元数据
from app.models.user import User

metadata = User.metadata


def migrate(connection: Connection | None = None) -> None:
    context.configure(
        connection=connection,
        url=settings.database_url or "mysql+asyncmy://",
        target_metadata=metadata,
        literal_binds=connection is None,
    )
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    url = settings.database_url
    if url is None:
        raise RuntimeError("请先配置专用数据库账号和密码")
    engine = create_async_engine(url, hide_parameters=True)
    try:
        async with engine.connect() as conn:
            await conn.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(online())
