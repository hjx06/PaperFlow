import asyncio
from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError

from app.db.session import engine, sessions
from app.schemas.accounts import Registration
from app.services.accounts import register


async def create(data: Registration) -> None:
    if engine is None:
        raise SystemExit("请配置项目数据库")
    try:
        async with sessions.begin() as db:
            await register(db, data, admin=True)
        print("管理员创建成功")
    except HTTPException as exc:
        raise SystemExit(exc.detail) from None
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        account = Registration(
            username=input("用户名：").strip(),
            email=input("邮箱：").strip(),
            password=getpass("密码："),
        )
        if getpass("再次输入密码：") != account.password.get_secret_value():
            raise SystemExit("两次密码不一致")
        asyncio.run(create(account))
    except ValidationError:
        raise SystemExit("请检查用户名、邮箱和密码格式") from None
