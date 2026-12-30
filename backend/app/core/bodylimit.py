import contextlib
import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class _TooLarge(Exception):
    pass


class BodyLimitMiddleware:
    """Rejects request bodies over `limit` bytes, counting what actually arrives.

    Content-Length alone is not enough: chunked requests carry none.
    """

    def __init__(self, app: ASGIApp, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length", b"")
        exceeded = False
        received = 0

        async def reject() -> None:
            body = json.dumps(
                {"error": {"code": "payload_too_large", "message": "Request body is too large.", "details": None}}
            ).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
                }
            )
            await send({"type": "http.response.body", "body": body})

        async def limited_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    exceeded = True  # frameworks may catch the exception below; this flag is authoritative
                    raise _TooLarge
            return message

        async def tracking_send(message: Message) -> None:
            if not exceeded:  # whatever the app says about an oversized body is discarded
                await send(message)

        if declared.isdigit() and int(declared) > self.limit:
            await reject()
            return
        with contextlib.suppress(_TooLarge):
            await self.app(scope, limited_receive, tracking_send)
        if exceeded:
            await reject()
