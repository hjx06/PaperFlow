"""模型适配器契约。流中 text 为增量，用量为上游累计值。"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Generation:
    text: str
    model: str
    elapsed_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None


class LanguageModel(Protocol):
    async def generate(self, prompt: str, *, json_mode: bool = False) -> Generation: ...
    def stream(self, prompt: str) -> AsyncIterator[Generation]: ...
