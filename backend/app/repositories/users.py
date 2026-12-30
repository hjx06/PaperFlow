from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def find_user(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)
