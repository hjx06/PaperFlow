from datetime import datetime
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, PositiveInt, field_validator, model_validator

from app.schemas.library import Input


class Progress(Input):
    page: PositiveInt
    position: float = Field(ge=0, le=1, allow_inf_nan=False)
    mode: Literal["width", "page", "custom"] = "width"
    zoom: float = Field(default=1, ge=0.25, le=4, allow_inf_nan=False)
    rotation: Literal[0, 90, 180, 270] = 0


class Resume(Progress):
    model_config = ConfigDict(from_attributes=True)
    paper_id: int
    last_read: datetime


class Recent(Resume):
    title: str
    pages: int


Color = Literal["gold", "mint", "blue", "rose", "violet"]
Coordinate = Annotated[
    float, Field(allow_inf_nan=False, ge=-1000000, le=1000000, strict=True)
]
Rect = tuple[Coordinate, Coordinate, Coordinate, Coordinate]


class CreateMark(Input):
    page: PositiveInt
    rects: list[Rect] = Field(min_length=1, max_length=256)
    quote: str = Field(min_length=1, max_length=12000)
    note: str = Field(default="", max_length=8000)
    color: Color = "gold"

    @field_validator("rects")
    @classmethod
    def ordered(cls, value: list[Rect]) -> list[Rect]:
        if any(x >= u or y >= v for x, y, u, v in value):
            raise ValueError("标记矩形必须有正面积")
        return value


class Mark(CreateMark):
    model_config = ConfigDict(from_attributes=True)
    id: int
    paper_id: int
    created_at: datetime
    updated_at: datetime


class UpdateMark(Input):
    color: Color | None = None
    note: str | None = Field(None, max_length=8000)

    @model_validator(mode="after")
    def nonempty(self) -> "UpdateMark":
        if not self.model_fields_set or any(
            getattr(self, k) is None for k in self.model_fields_set
        ):
            raise ValueError("请提交颜色或批注")
        return self
