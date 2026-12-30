from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Result(BaseModel, Generic[T]):
    code: int = 0
    message: str = "操作成功"
    data: T
    request_id: str


class Health(BaseModel):
    status: str = "ok"


class SystemInfo(Health):
    name: str
    version: str
    environment: str
