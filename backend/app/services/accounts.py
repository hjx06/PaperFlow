import secrets
from collections import defaultdict, deque
from datetime import timedelta
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.security import create_token, hash_password, verify_password
from app.core.time import utc_now
from app.models.user import User, UserSession, UserSettings
from app.repositories.users import find_account, preferences, revoke_all
from app.schemas.accounts import (
    ChangePassword,
    Identity,
    Login,
    Options,
    Person,
    Registration,
    Ticket,
)

COOKIE = "pf_refresh"
PATH = "/api/v1/auth"
attempts: dict[str, deque[float]] = defaultdict(deque)


def limit(ip: str) -> None:
    """单进程滑动窗口，限制每个来源一分钟内尝试登录的次数。"""
    now = monotonic()
    for key in list(attempts):
        if attempts[key][-1] <= now - 60:
            del attempts[key]
    queue = attempts[ip]
    while queue and queue[0] <= now - 60:
        queue.popleft()
    if len(queue) >= 20:
        raise HTTPException(429, "登录过于频繁，请稍后重试")
    queue.append(now)


async def register(
    db: AsyncSession, data: Registration, *, admin: bool = False
) -> User:
    """密码哈希移到工作线程。两次 flush 共用外层事务，唯一约束兜底并发冲突。"""
    for value, label in [(data.username, "用户名"), (data.email, "邮箱")]:
        if await find_account(db, value):
            raise HTTPException(409, label + "已被使用")
    user = User(
        username=data.username,
        email=data.email,
        role="admin" if admin else "user",
        password_hash=await run_in_threadpool(
            hash_password, data.password.get_secret_value()
        ),
    )
    try:
        db.add(user)
        await db.flush()
        db.add(UserSettings(user_id=user.id))
        await db.flush()
    except IntegrityError as exc:
        if exc.orig.args[0] != 1062:
            raise
        raise HTTPException(409, "用户名或邮箱已被使用") from None
    await db.refresh(user)
    return user


def valid(record: UserSession) -> bool:
    return record.revoked_at is None and record.expires_at > utc_now()


async def identity(db: AsyncSession, user: User) -> Identity:
    return Identity(
        user=Person.model_validate(user),
        settings=Options.model_validate(await preferences(db, user.id)),
    )


async def issue(
    db: AsyncSession, user: User, row: UserSession, response: Response
) -> Ticket:
    """每次刷新替换摘要，旧 Cookie 无法再次命中。续签不会延长绝对到期时间。"""
    raw = secrets.token_urlsafe(48)
    row.digest = sha256(raw.encode()).hexdigest()
    row.last_used_at = utc_now()
    db.add(row)
    await db.flush()
    response.set_cookie(
        COOKIE,
        raw,
        httponly=True,
        secure=settings.environment.lower() in ("production", "prod"),
        samesite="lax",
        path=PATH,
        max_age=int((row.expires_at - row.last_used_at).total_seconds())
        if row.remember
        else None,
    )
    who = await identity(db, user)
    return Ticket(
        user=who.user, settings=who.settings, access_token=create_token(user.id, row.id)
    )


async def login(db: AsyncSession, data: Login, response: Response) -> Ticket:
    user = await find_account(db, data.account)
    if not user or not await run_in_threadpool(
        verify_password, data.password.get_secret_value(), user.password_hash
    ):
        raise HTTPException(401, "用户名或密码错误")
    # 在哈希校验期间可能发生改密或禁用。锁定并重新读取，避免为旧凭据签发新会话。
    original = user.password_hash
    await db.refresh(user, with_for_update=True)
    if original != user.password_hash or not user.is_active:
        raise HTTPException(403, "账号已禁用或凭据已变更")
    user.last_login_at = utc_now()
    row = UserSession(
        id=uuid4().hex,
        user_id=user.id,
        remember=data.remember,
        expires_at=user.last_login_at + timedelta(hours=720 if data.remember else 12),
    )
    return await issue(db, user, row, response)


async def by_cookie(db: AsyncSession, raw: str) -> UserSession | None:
    return await db.scalar(
        select(UserSession)
        .where(UserSession.digest == sha256(raw.encode()).hexdigest())
        .with_for_update()
    )


async def refresh(db: AsyncSession, raw: str, response: Response) -> Ticket:
    row = await by_cookie(db, raw)
    if not row or not valid(row):
        raise HTTPException(401, "登录已过期，请重新登录")
    user = await db.get(User, row.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "账号不可用")
    return await issue(db, user, row, response)


async def change_password(db: AsyncSession, user: User, data: ChangePassword) -> None:
    await db.refresh(user, with_for_update=True)
    current = data.current_password.get_secret_value()
    new = data.new_password.get_secret_value()
    if not await run_in_threadpool(verify_password, current, user.password_hash):
        raise HTTPException(400, "当前密码错误")
    if current == new:
        raise HTTPException(400, "新密码不能与当前密码相同")
    user.password_hash = await run_in_threadpool(hash_password, new)
    await revoke_all(db, user.id)


async def set_status(db: AsyncSession, actor: User, uid: int, active: bool) -> User:
    # 按主键顺序串行化管理员变更，防止两名管理员同时互相禁用。
    admins = list(
        await db.scalars(
            select(User.id)
            .where(User.role == "admin", User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
    )
    if actor.id not in admins:
        raise HTTPException(403, "当前权限已变更")
    if not active and (uid == actor.id or admins == [uid]):
        raise HTTPException(409, "不能禁用自己或最后一位可用管理员")
    target = await db.get(User, uid, with_for_update=True, populate_existing=True)
    if not target:
        raise HTTPException(404, "用户不存在")
    target.is_active = active
    if not active:
        await revoke_all(db, uid)
    return target
