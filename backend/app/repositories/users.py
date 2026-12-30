from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utc_now
from app.models.user import User, UserSession, UserSettings


async def find_account(db: AsyncSession, account: str) -> User | None:
    key = User.email if "@" in account else User.username
    return await db.scalar(select(User).where(key == account.strip()))


async def preferences(db: AsyncSession, uid: int) -> UserSettings:
    row = await db.get(UserSettings, uid)
    if not row:
        row = UserSettings(user_id=uid)
        db.add(row)
        await db.flush()
    return row


async def revoke_all(db: AsyncSession, uid: int) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.user_id == uid, UserSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )


async def search(
    db: AsyncSession,
    q: str,
    role: str | None,
    active: bool | None,
    page: int,
    size: int,
) -> tuple[int, list[User]]:
    query = select(User)
    if q.strip():
        term = q.strip()
        query = query.where(
            User.username.contains(term, autoescape=True)
            | User.email.contains(term, autoescape=True)
        )
    if role:
        query = query.where(User.role == role)
    if active is not None:
        query = query.where(User.is_active == active)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.scalars(
        query.order_by(User.id.desc()).offset((page - 1) * size).limit(size)
    )
    return total or 0, list(rows)
