from typing import Literal

from pydantic import BaseModel, Field, PositiveInt, model_validator

from app.schemas.library import Input

Mode = Literal["bm25", "vector", "hybrid"]


class Scope(Input):
    ids: list[PositiveInt] | None = Field(None, max_length=200)
    folder: PositiveInt | None = None

    @model_validator(mode="after")
    def exclusive(self) -> "Scope":
        if self.ids is not None and self.folder is not None:
            raise ValueError("范围冲突")
        return self


class Search(Input):
    query: str = Field(min_length=1, max_length=500)
    scope: Scope = Field(default_factory=Scope)
    mode: Mode = "hybrid"
    top_k: int = Field(5, ge=1, le=10)


class Evidence(BaseModel):
    paper_id: PositiveInt
    title: str
    chunk_id: str
    version: PositiveInt
    page: PositiveInt
    section: str | None
    boxes: list[tuple[float, float, float, float]]
    text: str
    citation: PositiveInt
    channels: list[str]


class Results(BaseModel):
    items: list[Evidence]
    elapsed_ms: float
    mode: Mode
    indexed: int
    total: int
    notice: str


class Batch(Input):
    ids: list[PositiveInt] = Field(min_length=1, max_length=50)
    rebuild: bool = False


class Progress(BaseModel):
    paper_id: int
    id: int | None = None
    status: str = "none"
    done: int = 0
    total: int = 0
    skipped: int = 0
    chunks: int = 0
    error: str | None = None
    active: str | None = None
