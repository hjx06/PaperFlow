import asyncio

from sqlalchemy import text

from app.db import session


async def check_database() -> None:
    """执行真实查询，超时涵盖连接池等待、握手和 SQL 执行。"""
    if session.engine is None:
        raise ConnectionError("未配置")
    async with asyncio.timeout(5):
        async with session.engine.connect() as conn:
            if await conn.scalar(text("SELECT 1")) != 1:
                raise ConnectionError("探测失败")
