import json
from collections.abc import AsyncGenerator

import anyio
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from .providers import TextDelta
from .schemas import ExperimentRead


def frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def frames(
    events: AsyncGenerator[TextDelta | ExperimentRead, None],
) -> AsyncGenerator[str, None]:
    try:
        async for event in events:
            if isinstance(event, TextDelta):
                yield frame("delta", {"text": event.text})
            else:
                run = event.runs[0]
                if run.error_code:
                    yield frame("error", {"code": run.error_code, "message": run.error})
                yield frame("done", event.model_dump(mode="json"))
    except SQLAlchemyError:
        yield frame(
            "error", {"code": "database_error", "message": "Database operation failed."}
        )
    finally:
        with anyio.CancelScope(shield=True):
            await events.aclose()


class GenerationStream(StreamingResponse):
    media_type = "text/event-stream"

    def __init__(self, content: AsyncGenerator[str, None]):
        super().__init__(
            content,
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
        self._content = content

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Listen for disconnects even while an upstream provider has yet to emit text.
        async with anyio.create_task_group() as group:

            async def send_events() -> None:
                try:
                    await self.stream_response(send)
                except OSError:
                    pass
                finally:
                    with anyio.CancelScope(shield=True):
                        await self._content.aclose()
                    group.cancel_scope.cancel()

            group.start_soon(send_events)
            await self.listen_for_disconnect(receive)
            group.cancel_scope.cancel()
