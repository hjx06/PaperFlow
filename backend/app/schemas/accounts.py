from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)


def strong(value: SecretStr) -> SecretStr:
    raw = value.get_secret_value()
    if (
        not 8 <= len(raw) <= 128
        or not any(c.isalpha() for c in raw)
        or not any(c.isdecimal() for c in raw)
    ):
        raise ValueError("密码须为 8 至 128 位，包含字母和数字")
    return value


Password = Annotated[
    SecretStr, AfterValidator(strong), Field(description="8 至 128 位，包含字母和数字")
]
Theme = Literal["light", "dark", "system"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Registration(Input):
    username: str = Field(
        pattern=r"^[a-zA-Z][a-zA-Z0-9_]{2,31}$",
        description="字母开头，3 至 32 位字母、数字或下划线",
    )
    email: EmailStr = Field(description="注册邮箱")
    password: Password

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.lower()


class Login(Input):
    account: str = Field(min_length=1, max_length=254, description="用户名或邮箱")
    password: SecretStr = Field(min_length=1, max_length=128, description="登录密码")
    remember: bool = Field(False, description="保持登录 30 天")


class ChangePassword(Input):
    current_password: SecretStr = Field(
        min_length=1, max_length=128, description="当前密码"
    )
    new_password: Password


class Profile(Input):
    nickname: str | None = Field(
        None, max_length=64, description="昵称，留空使用用户名"
    )
    bio: str | None = Field(None, max_length=300, description="个人简介")


class Preferences(Input):
    theme: Theme | None = Field(None, description="浅色、深色或跟随系统")
    compact: bool | None = Field(None, description="默认折叠导航")


class Options(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    theme: Theme
    compact: bool


class Person(BaseModel):
    # 只投影对外字段。ORM 新增内部字段时不会进入响应。
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    nickname: str | None
    bio: str | None
    avatar: str | None
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class Identity(BaseModel):
    user: Person
    settings: Options


class Ticket(Identity):
    access_token: str


class Status(Input):
    is_active: bool = Field(description="启用或禁用账号")


class Page(BaseModel):
    total: int
    items: list[Person]


class Statistics(BaseModel):
    total: int
    active: int
    disabled: int
    recent: int = Field(description="过去七天注册人数")
