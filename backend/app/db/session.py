from collections.abc import AsyncIterator

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

url = settings.database_url
engine = (
    create_async_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=4,
        pool_recycle=1800,
        connect_args={"connect_timeout": 3},
        hide_parameters=True,
    )
    if url is not None
    else None
)
sessions = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """每个请求共享一个事务，正常退出提交，异常退出自动回滚。"""
    if engine is None:
        raise HTTPException(503, "数据库未配置")
    async with sessions.begin() as session:
        yield session
