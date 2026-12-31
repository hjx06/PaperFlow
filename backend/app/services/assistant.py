import asyncio
import json
import logging
from contextlib import aclosing
from time import monotonic
from typing import Any

from fastapi import Request, Response
from starlette.types import Receive, Scope, Send

from app.ai.deepseek import DeepSeek, ModelError, problem
from app.ai.prompts import messages
from app.core.config import settings
from app.core.exceptions import failure
from app.models.ai import Call
from app.rag.evidence import Evidence
from app.repositories.ai import finish
from app.schemas.ai import Selection


class AssistantResponse(Response):
    """鉴权事务关闭后才握手，断开监听覆盖等待响应头和正文两个阶段。"""

    media_type = "text/event-stream"

    def __init__(
        self,
        request: Request,
        data: Selection | tuple[str, str],
        call: Call,
        turn: tuple[int, int] | None = None,
        synthesis: tuple | None = None,
        comparison: tuple[int, list[str], list[str]] | None = None,
        review: tuple[int, list[Evidence]] | None = None,
    ):
        super().__init__(
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        )
        del self.headers["content-length"]
        self.request = request
        self.data = data
        self.call = call
        self.turn = turn
        self.review = review
        self.comparison = comparison
        self.synthesis = synthesis

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def disconnected() -> None:
            while (await receive())["type"] != "http.disconnect":
                pass

        monitor = asyncio.create_task(disconnected())
        work = asyncio.create_task(self.run(scope, receive, send))
        try:
            await asyncio.wait({monitor, work}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            monitor.cancel()
            work.cancel()
            await asyncio.gather(monitor, work, return_exceptions=True)

    async def run(self, scope: Scope, receive: Receive, send: Send) -> None:
        call = self.call
        start = monotonic()
        opened = False
        error = None

        async def event(name: str, **values: Any) -> None:
            payload = json.dumps(
                {"request_id": call.request_id, **values}, ensure_ascii=False
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": f"event: {name}\ndata: {payload}\n\n".encode(),
                    "more_body": True,
                }
            )

        system, prompt = (
            self.data if isinstance(self.data, tuple) else messages(self.data)
        )
        answer = ""
        checkpoint = start
        warning = None
        if self.turn:
            from app.services.dialog import persist
        client: DeepSeek = self.request.app.state.llm
        truncated = False
        try:
            async with asyncio.timeout(settings.llm_timeout):
                async with aclosing(
                    client.stream(
                        prompt,
                        system=system,
                        **({"structured": True} if self.synthesis else {}),
                    )
                ) as stream:
                    await anext(stream)
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 200,
                            "headers": self.raw_headers,
                        }
                    )
                    opened = True
                    await event("meta", model=call.requested_model)
                    async for part in stream:
                        if part.model:
                            call.model = part.model
                        if part.text:
                            if call.first_ms is None:
                                call.first_ms = part.elapsed_ms
                            if self.turn:
                                answer += part.text
                                if monotonic() - checkpoint >= 0.6:
                                    await persist(self.turn, call, answer)
                                    checkpoint = monotonic()
                            if self.review or self.comparison or self.synthesis:
                                answer += part.text
                                if len(answer) > 36000:
                                    raise ModelError("structure", "报告过长，未发布")
                            else:
                                await event("delta", text=part.text)
                        if part.finish_reason == "length":
                            truncated = True
                        for key in ("input_tokens", "output_tokens", "total_tokens"):
                            if getattr(part, key) is not None:
                                setattr(call, key, getattr(part, key))
                if self.synthesis and not truncated:
                    from app.services.synthesis import publish

                    await event("phase", stage="核验引用并保存候选稿")
                    await publish(
                        call.user_id, call.request_id, answer, *self.synthesis
                    )
                if self.comparison and not truncated:
                    from app.repositories.comparison import publish_analysis
                    from app.services.comparison import validate

                    key, keys, dims = self.comparison
                    await event("phase", stage="核对跨篇引用")
                    data = validate(answer, keys, dims)
                    await event("phase", stage="保存中")
                    await publish_analysis(call.user_id, key, data)
                if self.review and not truncated:
                    from app.repositories.review import publish
                    from app.services.review import parse_report

                    await event("phase", stage="校验中")
                    parsed = parse_report(answer, self.review[1])
                    await event("phase", stage="保存中")
                    await publish(self.review[0], call.user_id, parsed)
                call.status = "truncated" if truncated else "completed"
        except (asyncio.CancelledError, ConnectionError):
            call.status = "stopped"
            return
        except Exception as exc:  # noqa: BLE001  协议边界屏蔽携带敏感信息的异常
            error = problem(exc)
            call.status = "failed"
            call.error = error.kind
        finally:
            call.elapsed_ms = round((monotonic() - start) * 1000)
            try:
                if self.turn:
                    warning = await asyncio.shield(persist(self.turn, call, answer))
                else:
                    await asyncio.shield(finish(call))
            except Exception:  # noqa: BLE001  协议边界屏蔽携带敏感信息的异常
                logging.getLogger("uvicorn.error").error(
                    "AI log write failed id=%s", call.request_id
                )
        if error:
            if not opened:
                await failure(
                    self.request, error.status, 10000 + error.status, error.message
                )(scope, receive, send)
                return
            await event("error", message=error.message, category=error.kind)
        else:
            await event(
                "usage",
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                total_tokens=call.total_tokens,
            )
            await event(
                "done",
                status=call.status,
                model=call.model,
                **({"warning": warning} if self.turn else {}),
            )
        await send({"type": "http.response.body", "body": b""})
