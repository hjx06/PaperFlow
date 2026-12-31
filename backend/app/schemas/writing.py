from typing import Annotated, Literal

from pydantic import Field, PositiveInt, model_validator

from app.schemas.reader import CreateMark
from app.schemas.review import Strict

Key = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]
Title = Annotated[str, Field(min_length=1, max_length=150)]
Refs = Annotated[list[Key], Field(max_length=60)]
Ids = Annotated[list[PositiveInt], Field(max_length=50)]


class Capture(Strict):
    kind: Literal["selection", "annotation", "comparison", "review", "chat", "chunk"]
    parent: PositiveInt
    codes: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=32
    )
    selection: CreateMark | None = None
    summary: str = Field(default="", max_length=12000)
    separate: bool = False


class Personal(Strict):
    title: Title
    body: str = Field(default="", max_length=15000)
    topic: PositiveInt | None = None
    favorite: bool = False
    tags: list[Annotated[str, Field(min_length=1, max_length=32)]] = Field(
        default_factory=list, max_length=16
    )
    refs: Refs = []
    summary: str = Field(default="", max_length=12000)
    revision: int = 0
    deleted: bool = False


class TopicName(Strict):
    name: str = Field(min_length=1, max_length=64)


class Paragraph(Strict):
    kind: Literal["作者陈述", "综合推断", "单篇推断", "分析推断", "待考证", ""] = ""
    id: Key
    text: str = Field(max_length=4000)
    refs: Refs
    status: Literal[
        "个人观点",
        "待复核",
        "已修改，需复核",
        "经人工核对",
        "AI 归纳，待复核",
        "来源失效",
    ] = "个人观点"


class Section(Strict):
    task: str = Field(default="", max_length=240)
    target: int = Field(default=0, ge=0, le=3000)
    id: Key
    title: Title
    notes: Ids = []
    paragraphs: list[Paragraph] = Field(max_length=70)


class CitationInfo(Strict):
    category: Literal["J", "C", "M", "Z"] = "Z"
    basis: Annotated[str, Field(min_length=1, max_length=300)]
    authors: str = Field(default="", max_length=1024)
    venue: str = Field(default="", max_length=512)
    year: str = Field(default="", pattern=r"^(?:[12]\d{3})?$")
    volume: str = Field(default="", max_length=24)
    issue: str = Field(default="", max_length=24)
    pages: str = Field(default="", max_length=40)
    doi: str = Field(default="", max_length=255)


class Manuscript(Strict):
    strategy: Literal["解释一种现象", "比较不同方法", "分析争议与适用条件"] = (
        "比较不同方法"
    )
    bibliography: dict[str, CitationInfo] = Field(default_factory=dict, max_length=60)
    schema_version: Literal[1] = 1
    title: Title
    question: str = Field(default="", max_length=500)
    language: Literal["中文", "English"] = "中文"
    target: int = Field(default=1000, ge=200, le=3000)
    multi: bool = False
    notes: Ids = []
    refs: Refs = []
    sections: list[Section] = Field(min_length=1, max_length=15)
    revision: int = 0

    @model_validator(mode="after")
    def check_ids(self) -> "Manuscript":
        ids = []
        for s in self.sections:
            ids.append(s.id)
            if not set(s.notes) <= set(self.notes):
                raise ValueError("笔记不在范围内")
            for p in s.paragraphs:
                ids.append(p.id)
                if not set(p.refs) <= set(self.refs) or len(p.refs) != len(set(p.refs)):
                    raise ValueError("引用范围错误")
        if (
            len(ids) != len(set(ids))
            or len(ids) > 200
            or len(self.refs) != len(set(self.refs))
        ):
            raise ValueError("编号冲突")
        return self


class Prepare(Strict):
    revision: PositiveInt
    section: Key | None = None


class Send(Strict):
    previous: list[Key] = Field(default_factory=list, max_length=10)
    ticket: Key
    keys: Refs
    private: Ids = []
    confirmed: Literal[True]


class Claim(Strict):
    text: str = Field(min_length=1, max_length=600)
    kind: Literal["作者陈述", "综合推断", "分析推断"]
    refs: list[PositiveInt] = Field(min_length=1, max_length=10)


class Generated(Strict):
    index: PositiveInt
    paragraphs: list[Claim] = Field(max_length=10)
    gaps: list[Annotated[str, Field(min_length=1, max_length=180)]] = Field(
        max_length=3
    )


class Answer(Strict):
    schema_version: int = Field(ge=1, le=1)
    sections: list[Generated] = Field(min_length=1, max_length=15)
