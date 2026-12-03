from starlette.datastructures import URL, Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class BrowserOriginMiddleware:
    """Apply an origin check to browser writes while supporting command-line clients."""

    def __init__(self, app: ASGIApp, frontend_origin: str):
        self.app = app
        self.frontend_origin = frontend_origin.rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in {
            "GET",
            "HEAD",
            "OPTIONS",
        }:
            origin = Headers(scope=scope).get("origin")
            url = URL(scope=scope)
            if origin is not None and origin not in {
                self.frontend_origin,
                f"{url.scheme}://{url.netloc}",
            }:
                response = JSONResponse(
                    {"detail": "Browser origin is not allowed."}, status_code=403
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
