"""Vercel serverless entrypoint for the CSIT Study Assistant FastAPI app."""

from __future__ import annotations

from typing import Any

from app.main import app


class StripApiPrefixMiddleware:
    """Strip `/api` prefix from incoming Vercel paths so core FastAPI routes match."""

    def __init__(self, asgi_app: Any) -> None:
        self.app = asgi_app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") in {"http", "websocket"}:
            path = scope.get("path", "")
            if path == "/api":
                scope = {**scope, "path": "/"}
            elif path.startswith("/api/"):
                scope = {**scope, "path": path[4:]}
        await self.app(scope, receive, send)


app.add_middleware(StripApiPrefixMiddleware)
