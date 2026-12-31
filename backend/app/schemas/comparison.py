from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.schemas.review import Strict

Dim = Literal[
    "problem",
    "object",
    "methods",
    "experiments",
    "metrics",
    "results",
    "contributions",
    "limitations",
]
DIMS = {
    "problem": "研究问题",
    "object": "研究对象",
    "methods": "核心方法",
    "experiments": "实验数据",
    "metrics": "评价指标",
    "results": "主要结果",
    "contributions": "贡献",
    "limitations": "局限",
}
Key = Annotated[str, Field(pattern=r"^[A-D][1-9]\d?$")]
Id = Annotated[int, Field(gt=0)]


class Pick(Strict):
    paper_id: Id
    review_id: Id | None = None


class Title(Strict):
    title: str = Field(min_length=1, max_length=120)


class Plan(Strict):
    members: list[Pick] = Field(min_length=2, max_length=4)
    dimensions: list[Dim] = Field(min_length=1, max_length=8)
    question: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def unique(self) -> "Plan":
        if len({p.paper_id for p in self.members}) != len(self.members) or len(
            set(self.dimensions)
        ) != len(self.dimensions):
            raise ValueError("文献或维度重复")
        return self


class Confirm(Strict):
    ticket: str = Field(pattern="^[a-f0-9]{32}$")
    keys: list[Key] = Field(min_length=2, max_length=128)
    confirmed: bool


class Part(Strict):
    member: Literal["A", "B", "C", "D"]
    text: str = Field(min_length=1, max_length=320)
    refs: list[Key] = Field(min_length=1, max_length=5)


class Insight(Strict):
    dimension: Dim
    kind: Literal["共同点", "差异", "适用条件", "限制"]
    parts: list[Part] = Field(min_length=1, max_length=4)


class Analysis(Strict):
    schema_version: int = Field(ge=1, le=1)
    findings: list[Insight] = Field(min_length=1, max_length=10)
    questions: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        max_length=4
    )
