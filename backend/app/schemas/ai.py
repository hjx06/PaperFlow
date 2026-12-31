from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.core.config import settings
from app.schemas.library import Input

Action = Literal["translate", "explain", "summarize", "ask"]
LoggedAction = Literal[Action, "rag_qa", "paper_review", "paper_compare", "synthesis"]
Status = Literal["running", "completed", "stopped", "truncated", "failed"]


class Selection(Input):
    page: PositiveInt
    action: Action
    quote: str = Field(min_length=1)
    question: str | None = None
    target: Literal["中文", "英文"] = "中文"
    confirmed: Literal[True]

    @model_validator(mode="after")
    def limits(self) -> "Selection":
        if len(self.quote) > settings.llm_selection_limit:
            raise ValueError("选段过长")
        if (self.action == "ask") != bool(self.question) or len(
            self.question or ""
        ) > settings.llm_question_limit:
            raise ValueError("问题缺失或过长")
        return self


class Availability(BaseModel):
    configured: bool
    model: str | None
    actions: list[Action]
    selection_limit: int
    question_limit: int
    per_minute: int


class Filters(Input):
    error: str | None = Field(None, max_length=32)
    request_id: str | None = Field(None, max_length=32)
    start: date | None = None
    end: date | None = None
    action: LoggedAction | None = None
    status: Status | None = None
    model: str | None = Field(None, max_length=96)
    page: int = Field(1, ge=1, le=1000000)
    size: int = Field(10, ge=1, le=50)


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    request_id: str
    user_id: int
    action: LoggedAction
    requested_model: str
    model: str | None
    status: Status
    error: str | None
    started_at: datetime
    ended_at: datetime | None
    first_ms: int | None
    elapsed_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None


class Report(BaseModel):
    states: dict[str, int]
    usage: dict
    trend: list[dict]
    modules: dict[str, int]
    errors: dict[str, int]
    latency: dict
    finished: int
    percent: float | None
    refreshed: datetime
    count: int
    successes: int
    tokens: int | None
    unknown: int
    avg_ms: float | None
    rows: list[Record]
