from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class GroupName(Input):
    name: str = Field(min_length=1, max_length=64, description="个人文件夹或标签名称")


class Group(GroupName):
    model_config = ConfigDict(from_attributes=True)
    id: int


class Edit(Input):
    title: str | None = Field(None, min_length=1, max_length=512)
    authors: str | None = Field(None, max_length=1024)
    year: int | None = Field(None, ge=1000, le=9999)
    venue: str | None = Field(None, max_length=512)
    doi: str | None = Field(None, max_length=255)
    abstract: str | None = Field(None, max_length=12000)
    folder_id: PositiveInt | None = None
    tag_ids: list[PositiveInt] | None = Field(None, max_length=100)

    @model_validator(mode="after")
    def check_fields(self) -> "Edit":
        if not self.model_fields_set or any(
            getattr(self, k) is None
            for k in self.model_fields_set & {"title", "tag_ids"}
        ):
            raise ValueError("标题或标签列表无效")
        return self


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    folder_id: int | None
    title: str
    authors: str | None
    year: int | None
    venue: str | None
    doi: str | None
    abstract: str | None
    filename: str
    size: int
    pages: int
    favorite: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
    tags: list[Group] = Field(default_factory=list)


class QueryParams(Input):
    stage: Literal["none", "busy", "keyword", "ready", "failed", "retry"] | None = None
    indexed: bool | None = None
    q: str = Field("", max_length=255)
    folder: int | None = Field(None, ge=0, description="0 表示未分类")
    tag: PositiveInt | None = None
    year: int | None = Field(None, ge=1000, le=9999)
    favorite: bool = False
    trash: bool = False
    sort: Literal["created", "updated", "year", "title", "deleted"] = "created"
    page: int = Field(1, ge=1, le=1000000)
    size: int = Field(15, ge=1, le=50)


class Listing(BaseModel):
    total: int
    items: list[Record]


class Overview(BaseModel):
    total: int
    favorites: int
    unfiled: int
    recent: list[Record]
    max_file_mb: int


class Favorite(Input):
    favorite: bool


class Batch(Input):
    ids: list[PositiveInt] = Field(min_length=1, max_length=100)
    action: Literal["move", "tag", "trash", "restore"]
    folder_id: PositiveInt | None = None
    tag_id: PositiveInt | None = None

    @model_validator(mode="after")
    def check_target(self) -> "Batch":
        if self.action == "move" and "folder_id" not in self.model_fields_set:
            raise ValueError("请明确指定目标文件夹或未分类")
        if (self.action == "tag") != (self.tag_id is not None) or (
            self.action != "move" and self.folder_id is not None
        ):
            raise ValueError("操作和目标不匹配")
        return self
