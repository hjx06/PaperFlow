from typing import Annotated, Literal

from pydantic import ConfigDict, Field, model_validator

from app.schemas.library import Input


class Strict(Input):
    model_config = ConfigDict(strict=True)


Short = Annotated[str, Field(max_length=150)]
Label = Annotated[str, Field(min_length=1, max_length=520)]
Number = Annotated[int, Field(ge=1, le=32)]


class Claim(Strict):
    text: Label
    kind: Literal["author", "inference"]
    refs: list[Number] = Field(min_length=1, max_length=8)


class ResultRow(Strict):
    note: Short = ""
    dataset: Short
    setting: Short
    method: Short
    metric: Annotated[str, Field(min_length=1, max_length=100)]
    value: Annotated[str, Field(min_length=1, max_length=60)]
    unit: Short
    refs: list[Number] = Field(min_length=1, max_length=8)


class Report(Strict):
    version: int = Field(ge=1, le=1)
    summary: list[Claim] = Field(min_length=1, max_length=5)
    background: list[Claim] = Field(max_length=6)
    methods: list[Claim] = Field(max_length=8)
    experiments: list[Claim] = Field(max_length=6)
    results: list[ResultRow] = Field(max_length=12)
    contributions: list[Claim] = Field(max_length=6)
    limitations: list[Claim] = Field(max_length=6)
    questions: list[Annotated[str, Field(min_length=1, max_length=250)]] = Field(
        max_length=6
    )
    gaps: list[Label] = Field(max_length=10)


class Choice(Strict):
    ticket: str = Field(pattern="^[a-f0-9]{32}$")
    ids: list[Annotated[str, Field(min_length=1, max_length=128)]] = Field(
        min_length=1, max_length=32
    )
    confirmed: bool

    @model_validator(mode="after")
    def explicit(self) -> "Choice":
        if not self.confirmed or len(set(self.ids)) != len(self.ids):
            raise ValueError("需明确确认且不能重复选择")
        return self


class Node(Strict):
    id: str = Field(pattern="^[A-Za-z0-9_-]{1,64}$")
    parent: str | None
    title: Label
    note: str = Field(max_length=1000)
    refs: list[Number] = Field(max_length=32)
    folded: bool
    origin: Literal["report", "outline", "manual", "group"]
    edited: bool


class Change(Strict):
    revision: int = Field(ge=1)
    tree: list[Node] = Field(min_length=1, max_length=240)

    @model_validator(mode="after")
    def structure(self) -> "Change":
        parents = {n.id: n.parent for n in self.tree}
        if (
            len(parents) != len(self.tree)
            or "root" not in parents
            or parents["root"] is not None
        ):
            raise ValueError("根节点或编号错误")
        for n in self.tree:
            key = n.id
            for _ in range(9):
                if key == "root":
                    break
                if not parents.get(key):
                    raise ValueError("孤立节点")
                key = parents[key]
            else:
                raise ValueError("层级过深或循环")
        return self
