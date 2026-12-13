"""Local HTTP + WebSocket server.

Listens only on 127.0.0.1. The browser extension authenticates with a pairing
token over the WebSocket, and the Origin header must be an extension origin.
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse

from . import __version__
from .audit import AuditLog
from .bootstrap import ensure_profile
from .chat import chat_reply
from .fill.mapper import Mapper
from .paths import audit_db_path, data_dir, profile_path
from .profile.parser import ProfileError, load_profile
from .protocol import (
    PROTOCOL_VERSION,
    PageSnapshot,
    VerifyResult,
    envelope,
)
from .runtime import load_or_create_token

logger = logging.getLogger("micropen.server")

ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver"}
MAX_SCREENSHOT_BYTES = 20 * 1024 * 1024

INDEX_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>micro pen daemon</title>
<style>
body{font-family:system-ui,sans-serif;max-width:38rem;margin:4rem auto;padding:0 1.5rem;line-height:1.6;color:#222}
code{background:#f2f2f4;padding:.15rem .35rem;border-radius:.25rem}
@media (prefers-color-scheme:dark){body{background:#111;color:#eee}code{background:#222}}
</style></head>
<body>
<h1>micro pen</h1>
<p>The local daemon is running. It only listens on <code>127.0.0.1</code>.</p>
<p>Use the browser extension to fill a form. The pairing token is printed in the
terminal where you started <code>micro-pen serve</code>, or shown by
<code>micro-pen token</code>.</p>
</body></html>
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_profile()
    app.state.token = load_or_create_token()
    app.state.audit = AuditLog(audit_db_path())
    app.state.profile = None
    app.state.profile_mtime = 0.0
    logger.info("data directory: %s", data_dir())
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="micro pen", version=__version__, lifespan=lifespan)

    @app.middleware("http")
    async def host_guard(request: Request, call_next):
        if not _host_allowed(request.headers.get("host", "")):
            return JSONResponse({"ok": False, "error": "forbidden host"}, status_code=403)
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    async def index() -> str:
        return INDEX_HTML

    @app.get("/health")
    async def health() -> dict[str, object]:
        path = profile_path()
        profile = _peek_profile(app, path)
        return {
            "ok": True,
            "version": __version__,
            "protocol": PROTOCOL_VERSION,
            "data_dir": str(data_dir()),
            "profile": {
                "exists": path.is_file(),
                "facts": len(profile.facts) if profile else 0,
                "warnings": len(profile.warnings) if profile else 0,
            },
            "model": {"provider": "none", "status": "not_configured"},
        }

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        if not _host_allowed(websocket.headers.get("host", "")):
            await websocket.close(code=4403)
            return
        origin = websocket.headers.get("origin", "")
        if not _origin_allowed(origin):
            await websocket.close(code=4403)
            return

        await websocket.accept()
        try:
            first = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        except (asyncio.TimeoutError, WebSocketDisconnect, ValueError):
            await websocket.close(code=4401)
            return

        if not isinstance(first, dict) or first.get("type") != "auth":
            await websocket.send_json({"type": "error", "error": "unauthorized"})
            await websocket.close(code=4401)
            return

        supplied = str(first.get("token", ""))
        if not secrets.compare_digest(supplied, app.state.token):
            await websocket.send_json({"type": "error", "error": "unauthorized"})
            await websocket.close(code=4401)
            return

        profile = _peek_profile(app, profile_path())
        await websocket.send_json(
            {
                "type": "hello",
                "v": PROTOCOL_VERSION,
                "server": "micropen",
                "version": __version__,
                "profile": {
                    "exists": profile_path().is_file(),
                    "facts": len(profile.facts) if profile else 0,
                    "warnings": len(profile.warnings) if profile else 0,
                },
            }
        )

        try:
            while True:
                message = await websocket.receive_json()
                await _handle_message(app, websocket, message)
        except WebSocketDisconnect:
            logger.info("extension disconnected")
        except Exception:
            logger.exception("websocket loop failed")
            try:
                await websocket.close(code=1011)
            except Exception:
                pass

    return app


app = create_app()


def _peek_profile(app: FastAPI, path: Path):
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    if app.state.profile is None or app.state.profile_mtime != mtime:
        try:
            app.state.profile = load_profile(path)
            app.state.profile_mtime = mtime
        except ProfileError as exc:
            logger.warning("cannot load profile: %s", exc)
            return None
    return app.state.profile


def _reload_profile(app: FastAPI):
    path = profile_path()
    if not path.is_file():
        raise ProfileError(f"No profile found at {path}. Run 'micro-pen init' first.")
    mtime = path.stat().st_mtime
    if app.state.profile is None or app.state.profile_mtime != mtime:
        app.state.profile = load_profile(path)
        app.state.profile_mtime = mtime
    return app.state.profile


async def _handle_message(app: FastAPI, websocket: WebSocket, message: object) -> None:
    if not isinstance(message, dict):
        await websocket.send_json(envelope("error", None, error="Expected a JSON object"))
        return

    message_type = str(message.get("type", ""))
    request_id = message.get("id")
    payload = message.get("payload") or {}
    if not isinstance(payload, dict):
        payload = {}

    try:
        if message_type == "ping":
            await websocket.send_json(envelope("pong", request_id))
            return

        if message_type == "profile.summary":
            profile = _reload_profile(app)
            await websocket.send_json(
                envelope("profile.summary", request_id, profile=profile.summary())
            )
            return

        if message_type == "plan.request":
            snapshot_data = payload.get("snapshot", payload)
            snapshot = PageSnapshot.model_validate(snapshot_data)
            profile = _reload_profile(app)
            plan = Mapper(profile).plan(snapshot)
            session_id = app.state.audit.start_session(
                url=snapshot.url,
                title=snapshot.title,
                profile_schema=profile.schema,
                profile_path=profile.path,
            )
            app.state.audit.record_plan(session_id, plan)
            plan.session_id = session_id
            await websocket.send_json(
                envelope("plan.proposed", request_id, plan=plan.model_dump(mode="json"))
            )
            return

        if message_type == "actions.verified":
            session_id = int(payload.get("session_id") or 0)
            if session_id <= 0:
                raise ValueError("A valid session_id is required")
            results = [
                VerifyResult.model_validate(item) for item in payload.get("results", [])
            ]
            app.state.audit.record_verification(session_id, results)
            await websocket.send_json(envelope("actions.verified", request_id, ok=True))
            return

        if message_type == "screenshot":
            session_id = int(payload.get("session_id") or 0)
            if session_id <= 0:
                raise ValueError("A valid session_id is required")
            data_url = str(payload.get("data_url", ""))
            if len(data_url) > MAX_SCREENSHOT_BYTES * 2:
                raise ValueError("Screenshot is too large")
            info = app.state.audit.save_screenshot(session_id, data_url)
            await websocket.send_json(envelope("screenshot.saved", request_id, **info))
            return

        if message_type == "chat":
            try:
                profile = _reload_profile(app)
            except ProfileError:
                profile = None
            reply = chat_reply(str(payload.get("text", "")), profile, data_dir())
            await websocket.send_json(envelope("chat.reply", request_id, reply=reply))
            return

        await websocket.send_json(
            envelope("error", request_id, error=f"Unknown message type: {message_type}")
        )
    except Exception as exc:  # noqa: BLE001 - the socket must stay usable
        logger.warning("request %s failed: %s", request_id, exc)
        try:
            await websocket.send_json(envelope("error", request_id, error=str(exc)))
        except Exception:
            pass


def _host_allowed(host: str) -> bool:
    hostname = host.rsplit(":", 1)[0] if ":" in host else host
    return hostname in ALLOWED_HOSTS


def _origin_allowed(origin: str) -> bool:
    if not origin:
        # Native local test clients do not send an Origin header.
        return True
    if origin.startswith(("chrome-extension://", "moz-extension://")):
        return True
    if os.environ.get("MICRO_PEN_DEV_ORIGINS") == "1":
        if origin.startswith(("http://localhost", "http://127.0.0.1")):
            return True
    return False
