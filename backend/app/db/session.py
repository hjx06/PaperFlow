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
        connect_args={"connect_timeout": 3, "init_command": "SET time_zone = '+00:00'"},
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
    # 文件系统不参与 SQL 事务。提交成功才清理旧头像，回滚则清理新文件。
    committed = False
    async with sessions() as session:
        try:
            async with session.begin():
                yield session
            committed = True
        finally:
            cleanup = session.info.get("old_avatar" if committed else "new_avatar")
            if not committed and session.info.get("new_paper"):
                cleanup = session.info["new_paper"]
            if cleanup:
                try:
                    cleanup.unlink(missing_ok=True)
                except OSError:
                    import logging

                    logging.getLogger("uvicorn.error").warning("存储文件清理失败")
