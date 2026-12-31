import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import aclosing
from time import monotonic
from typing import Any

import httpx

from app.ai.contracts import Generation
from app.core.config import settings


class ModelError(Exception):
    def __init__(self, kind: str, message: str, status: int = 502):
        self.kind, self.message, self.status = kind, message, status
        super().__init__(message)


def configured() -> bool:
    return bool(
        settings.llm_api_key.get_secret_value().strip()
        and settings.llm_base_url.rstrip("/")
        in ("https://api.deepseek.com", "https://api.deepseek.com/v1")
        and settings.llm_model in ("deepseek-flash", "deepseek-v4-pro")
    )


def problem(exc: Exception) -> ModelError:
    if isinstance(exc, ModelError):
        return exc
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return ModelError("timeout", "模型响应超时，请稍后重试", 504)
    if isinstance(exc, httpx.HTTPError):
        return ModelError("network", "无法连接模型服务或连接中断", 503)
    return ModelError("protocol", "模型响应不完整，请重试")


def check(response: httpx.Response) -> None:
    code = response.status_code
    if code in (401, 403):
        raise ModelError("credentials", "模型服务拒绝访问，请联系管理员检查授权")
    if code == 402:
        raise ModelError("balance", "模型服务余额不足，请联系管理员", 503)
    if code == 429:
        raise ModelError("rate", "模型服务繁忙，请稍后重试", 429)
    if not response.is_success:
        raise ModelError(
            "upstream", "模型服务暂不可用，请稍后重试", 503 if code >= 500 else 502
        )


def unpack(obj: dict[str, Any], start: float, key: str) -> Generation:
    if "error" in obj:
        raise ModelError("upstream", "模型服务中断")
    choice = (obj.get("choices") or [{}])[0]
    text = (choice.get(key) or {}).get("content") or ""
    model = obj.get("model", "")
    if not isinstance(text, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{0,96}", model):
        raise ValueError
    usage = obj.get("usage") or {}

    def count(field: str) -> int | None:
        n = usage.get(field)
        return n if type(n) is int and 0 <= n < 2**31 else None

    return Generation(
        text,
        model,
        round((monotonic() - start) * 1000),
        count("prompt_tokens"),
        count("completion_tokens"),
        count("total_tokens"),
        choice.get("finish_reason"),
    )


async def frames(response: httpx.Response) -> AsyncIterator[str]:
    # HTTPX 增量解码 UTF-8 和跨包换行，空行才结束事件。
    lines = []
    response.encoding = "utf-8"
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            lines.append(line[5:].lstrip(" "))
        elif not line and lines:
            payload = "\n".join(lines).strip()
            lines.clear()
            if payload:
                yield payload


class DeepSeek:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    def request(
        self, prompt: str, system: str, stream: bool, structured: bool = False
    ) -> httpx.Request:
        if not configured():
            raise ModelError("config", "AI 未配置，请联系管理员检查密钥和模型", 503)
        messages = [{"role": "user", "content": prompt}]
        if system:
            messages.insert(0, {"role": "system", "content": system})
        data: dict[str, Any] = {
            "messages": messages,
            "model": settings.llm_model,
            "stream": stream,
            "thinking": {"type": "disabled"},
            "max_tokens": settings.llm_max_tokens,
        }
        if structured:
            data["response_format"] = {"type": "json_object"}
        if stream:
            data["stream_options"] = {"include_usage": True}
        return self.client.build_request(
            "POST",
            settings.llm_base_url.rstrip("/") + "/chat/completions",
            headers={
                "Authorization": "Bearer " + settings.llm_api_key.get_secret_value()
            },
            json=data,
            timeout=httpx.Timeout(
                settings.llm_read_timeout, connect=settings.llm_connect_timeout
            ),
        )

    async def generate(self, prompt: str, *, json_mode: bool = False) -> Generation:
        if json_mode:
            raise ModelError("format", "仅支持纯文本")
        start = monotonic()
        try:
            async with asyncio.timeout(settings.llm_timeout):
                response = await self.client.send(self.request(prompt, "", False))
                check(response)
                result = unpack(response.json(), start, "message")
                if result.finish_reason != "stop" or not result.text.strip():
                    raise ModelError("incomplete", "模型回答不完整")
                return result
        except Exception as exc:  # noqa: BLE001  协议边界屏蔽携带敏感信息的异常
            raise problem(exc) from None

    async def stream(
        self, prompt: str, *, system: str = "", structured: bool = False
    ) -> AsyncIterator[Generation]:
        start = monotonic()
        try:
            response = await self.client.send(
                self.request(prompt, system, True, structured), stream=True
            )
            try:
                check(response)
                if (
                    not response.headers.get("content-type", "")
                    .lower()
                    .startswith("text/event-stream")
                ):
                    raise ValueError
                # 空增量表示 HTTP 握手成功，此时才允许下游发送 SSE 响应头。
                yield Generation("", "", 0)
                reason = None
                visible = False
                async with aclosing(frames(response)) as events:
                    while True:
                        async with asyncio.timeout(settings.llm_idle_timeout):
                            payload = await anext(events, None)
                        if payload is None:
                            raise ValueError
                        if payload == "[DONE]":
                            if reason == "length" or (reason == "stop" and visible):
                                return
                            raise ValueError
                        part = unpack(json.loads(payload), start, "delta")
                        if reason and part.text:
                            raise ValueError
                        visible = visible or bool(part.text.strip())
                        reason = reason or part.finish_reason
                        yield part
            finally:
                await response.aclose()
        except Exception as exc:  # noqa: BLE001  协议边界屏蔽携带敏感信息的异常
            raise problem(exc) from None
