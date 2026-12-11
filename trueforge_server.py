"""Serve Flask and the authenticated MCP endpoint on the same local port."""
from __future__ import annotations
import os
import secrets
from contextlib import asynccontextmanager
import uvicorn
from starlette.applications import Starlette
from starlette.middleware.wsgi import WSGIMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount
from app import app as flask_app
from config import Config
from trueforge_bridge.tools import mcp

TOKEN = os.getenv("TRUEFORGE_MCP_TOKEN", "").strip()
if len(TOKEN) < 32:
    raise RuntimeError("Set TRUEFORGE_MCP_TOKEN in .env to a random token of at least 32 characters.")


class RequireBearer:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        values = [value for key, value in scope.get("headers", []) if key.lower() == b"authorization"]
        expected = b"Bearer " + TOKEN.encode("utf-8")
        if len(values) != 1 or not secrets.compare_digest(values[0], expected):
            return await JSONResponse({"error": "Unauthorized"}, status_code=401,
                                      headers={"WWW-Authenticate": "Bearer"})(scope, receive, send)
        return await self.app(scope, receive, send)


mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_app):
    async with mcp.session_manager.run():
        yield


app = Starlette(routes=[Mount("/tools", app=RequireBearer(mcp_app)),
                        Mount("/", app=WSGIMiddleware(flask_app))], lifespan=lifespan)

if __name__ == "__main__":
    # Local demo only: legacy Flask endpoints do not have user authentication.
    uvicorn.run(app, host="127.0.0.1", port=Config.FLASK_PORT)
