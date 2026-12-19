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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse

from . import __version__
from .audit import AuditLog
from .bootstrap import ensure_profile
from .model.chat import chat_reply  # Model-backed chat with deterministic fallback
from .fill.mapper import Mapper
from .model import (
    ModelManager,
    RuntimeKind,
    detect_runtimes,
    get_runtime_info,
    create_client,
    ModelError,
)
from .model.manager import (
    KNOWN_MODELS,
    current_model_info,
    resolve_active_model,
    select_model,
)
from .paths import attachments_dir, audit_db_path, data_dir, profile_path
from .profile.parser import ProfileError, load_profile
from .profile.writer import set_fact
from .protocol import (
    PROTOCOL_VERSION,
    PageSnapshot,
    VerifyResult,
    envelope,
    ModelInfo,
    ModelProposeRequest,
    ModelProposeResponse,
    ChatMessage,
    ChatResponse,
    DocumentFolder,
    DocumentGrantRequest,
    DocumentListRequest,
    DocumentListResponse,
    FileUploadProposal,
    RuntimeListResponse,
    ModelListResponse,
    ModelDownloadRequest,
    ModelDownloadProgress,
    ModelDownloadResponse,
    DoctorResponse,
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
    app.state.model_manager = ModelManager()
    app.state.executor = ThreadPoolExecutor(max_workers=2)
    logger.info("data directory: %s", data_dir())
    yield
    app.state.executor.shutdown(wait=True)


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
        runtimes = detect_runtimes()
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
            "model": {
                "provider": "local",
                "runtimes": [r.display_name() for r in runtimes],
                "status": "ready" if runtimes else "no_runtime",
            },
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

        if message_type == "profile.set":
            key = str(payload.get("key", "")).strip()
            if not key:
                raise ValueError("Missing profile key")
            value = payload.get("value", "")
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError("Profile values must be text, numbers or booleans")
            text = str(value).strip() if isinstance(value, str) else value
            if isinstance(value, str) and not text:
                raise ValueError("Profile value cannot be empty")
            profile = _reload_profile(app)
            updated = set_fact(profile.path, key, text)
            app.state.profile = updated
            app.state.profile_mtime = updated.mtime
            await websocket.send_json(
                envelope("profile.set", request_id, ok=True, profile=updated.summary())
            )
            return

        if message_type == "plan.request":
            snapshot_data = payload.get("snapshot", payload)
            snapshot = PageSnapshot.model_validate(snapshot_data)
            profile = _reload_profile(app)

            # Create model client if runtime available
            model_client = None
            try:
                runtime, model_name, _ = resolve_active_model(app.state.model_manager)
                if runtime is not None and model_name:
                    model_client = create_client(runtime.kind, model_name, runtime.base_url)
            except Exception as e:
                logger.warning("Failed to create model client: %s", e)

            # Run plan in executor to avoid blocking event loop during model calls
            loop = asyncio.get_event_loop()
            plan = await loop.run_in_executor(
                app.state.executor,
                lambda: Mapper(profile, model_client=model_client).plan(snapshot)
            )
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

        # --- Stage 2: Model runtime handlers ---

        if message_type == "runtime.list":
            runtimes = detect_runtimes(
                include_cloud=payload.get("include_cloud", False),
                cloud_url=payload.get("cloud_url"),
            )
            current_kind = payload.get("current_kind")
            current = None
            if current_kind:
                current = next((r for r in runtimes if r.kind.value == current_kind), None)
            response = RuntimeListResponse(
                runtimes=[r.__dict__ for r in runtimes],
                current=current.__dict__ if current else None,
            )
            await websocket.send_json(envelope("runtime.list", request_id, **response.model_dump()))
            return

        if message_type == "model.list":
            manager = app.state.model_manager
            models = manager.list_models()
            default = manager.get_default_model()
            response = ModelListResponse(
                models=[m.__dict__ for m in models],
                default=default.name if default else None,
                total_size_bytes=manager.total_size_bytes(),
            )
            await websocket.send_json(envelope("model.list", request_id, **response.model_dump()))
            return

        if message_type == "model.download":
            manager = app.state.model_manager
            key = payload.get("key", "")
            if not key:
                await websocket.send_json(envelope("error", request_id, error="Missing model key"))
                return

            # Send progress updates
            def progress_cb(downloaded: int, total: int):
                try:
                    progress = ModelDownloadProgress(
                        key=key,
                        downloaded=downloaded,
                        total=total,
                        status="downloading" if downloaded < total else "completed",
                    )
                    websocket.send_json(envelope("model.download.progress", request_id, **progress.model_dump()))
                except Exception:
                    pass  # Ignore send errors during progress

            try:
                model_info = await asyncio.get_event_loop().run_in_executor(
                    None, manager.download_model, key, progress_cb
                )
                response = ModelDownloadResponse(success=True, model=model_info.__dict__)
            except Exception as e:
                response = ModelDownloadResponse(success=False, error=str(e))
            await websocket.send_json(envelope("model.download", request_id, **response.model_dump()))
            return

        if message_type == "model.select":
            manager = app.state.model_manager
            name = payload.get("name", "")
            if not name:
                await websocket.send_json(envelope("error", request_id, error="Missing model name"))
                return
            runtime, runtime_model, ok = select_model(manager, name)
            if not ok:
                await websocket.send_json(envelope("error", request_id, error=f"Model not found: {name}"))
                return
            info = current_model_info(manager)
            active = info.get("active")
            await websocket.send_json(
                envelope("model.select", request_id, ok=True, model=active, current=info)
            )
            return

        if message_type == "model.current":
            info = current_model_info(app.state.model_manager)
            await websocket.send_json(envelope("model.current", request_id, **info))
            return

        if message_type == "model.remove":
            manager = app.state.model_manager
            name = payload.get("name", "")
            if not name:
                await websocket.send_json(envelope("error", request_id, error="Missing model name"))
                return
            ok = manager.remove_model(name)
            await websocket.send_json(envelope("model.remove", request_id, ok=ok))
            return

        if message_type == "model.propose":
            try:
                request = ModelProposeRequest.model_validate(payload)
                profile = _reload_profile(app)
                runtimes = detect_runtimes()
                if not runtimes:
                    await websocket.send_json(
                        envelope("error", request_id, error="No local runtime available. Install Ollama, LM Studio, or llama.cpp server.")
                    )
                    return

                # Select active model from the user's persisted choice.
                model_name = request.model_name
                runtime, active_model, _ = resolve_active_model(app.state.model_manager, runtimes)
                if not model_name:
                    model_name = active_model
                elif runtime is None or model_name not in runtime.models:
                    for r in runtimes:
                        if model_name in r.models:
                            runtime = r
                            break
                if runtime is None or not model_name:
                    await websocket.send_json(
                        envelope("error", request_id, error="No model selected or available in the runtime.")
                    )
                    return

                client = create_client(runtime.kind, model_name, runtime.base_url, request.force_cpu)
                loop = asyncio.get_event_loop()
                response_data = await loop.run_in_executor(
                    app.state.executor,
                    lambda: client.propose(
                        [u.model_dump() for u in request.unresolved],
                        profile,
                    )
                )
                response = ModelProposeResponse(
                    proposals=[p.__dict__ for p in response_data.proposals],
                    model_name=response_data.model_name,
                    runtime_device=response_data.runtime_device,
                    raw_response=response_data.raw_response,
                )
                await websocket.send_json(envelope("model.propose", request_id, **response.model_dump()))
            except ModelError as e:
                await websocket.send_json(envelope("error", request_id, error=f"Model error: {e}"))
            except Exception as e:
                logger.exception("model.propose failed")
                await websocket.send_json(envelope("error", request_id, error=str(e)))
            return

        if message_type == "chat.message":
            try:
                profile = _reload_profile(app)
            except ProfileError:
                profile = None
            try:
                request = ChatMessage.model_validate(payload)
                page_context = request.page_context or ""
                runtime, model_name, _ = resolve_active_model(app.state.model_manager)
                loop = asyncio.get_event_loop()
                if runtime is None or not model_name:
                    reply = await loop.run_in_executor(
                        app.state.executor,
                        lambda: chat_reply(
                            request.text, profile, data_dir(), page_context=page_context
                        ),
                    )
                else:
                    client = create_client(runtime.kind, model_name, runtime.base_url)

                    # Support conversation history via _messages field (legacy)
                    messages = payload.get("_messages")
                    if messages:
                        reply = await loop.run_in_executor(
                            app.state.executor,
                            lambda: client.chat_with_history(
                                messages, profile, page_context=page_context
                            ),
                        )
                    else:
                        reply = await loop.run_in_executor(
                            app.state.executor,
                            lambda: client.chat(
                                request.text, profile, page_context=page_context
                            ),
                        )
                await websocket.send_json(envelope("chat.reply", request_id, reply=reply))
            except ModelError as e:
                await websocket.send_json(envelope("error", request_id, error=f"Model error: {e}"))
            except Exception as e:
                logger.exception("chat.message failed")
                await websocket.send_json(envelope("error", request_id, error=str(e)))
            return

        # --- Stage 2: Document handlers ---

        if message_type == "document.folders":
            # Return configured document folders from profile
            try:
                profile = _reload_profile(app)
                folders = []
                for doc in profile.documents:
                    folders.append({
                        "path": doc.path,
                        "label": doc.label,
                        "granted": doc.granted,
                    })
                await websocket.send_json(envelope("document.folders", request_id, folders=folders))
            except ProfileError:
                await websocket.send_json(envelope("document.folders", request_id, folders=[]))
            return

        if message_type == "document.grant":
            # Per-use grant for a folder (handled by profile update in real impl)
            # For now just acknowledge
            await websocket.send_json(envelope("document.grant", request_id, ok=True))
            return

        if message_type == "document.list":
            import os
            from pathlib import Path
            req_path = payload.get("path", "")
            if not req_path:
                await websocket.send_json(envelope("error", request_id, error="Missing path"))
                return
            path = Path(os.path.expanduser(req_path))
            if not path.exists() or not path.is_dir():
                await websocket.send_json(envelope("error", request_id, error="Path not found or not a directory"))
                return
            # Security: check against allowed folders
            try:
                profile = _reload_profile(app)
                allowed = False
                for doc in profile.documents:
                    if doc.granted and Path(doc.path).expanduser() in path.parents:
                        allowed = True
                        break
                if not allowed:
                    await websocket.send_json(envelope("error", request_id, error="Path not in granted folders"))
                    return
            except ProfileError:
                await websocket.send_json(envelope("error", request_id, error="No profile"))
                return

            recursive = payload.get("recursive", True)
            extensions = set(payload.get("extensions") or [])
            files = []
            try:
                for entry in path.rglob("*") if recursive else path.iterdir():
                    if not entry.is_file():
                        continue
                    if extensions and entry.suffix.lower() not in extensions:
                        continue
                    stat = entry.stat()
                    files.append({
                        "path": str(entry),
                        "name": entry.name,
                        "size_bytes": stat.st_size,
                        "mime_type": None,
                        "modified_at": str(stat.st_mtime),
                    })
            except Exception as e:
                await websocket.send_json(envelope("error", request_id, error=str(e)))
                return
            await websocket.send_json(envelope("document.list", request_id, files=files))
            return

        if message_type == "file.upload.propose":
            # Propose a file for upload field from the attachments directory
            try:
                profile = _reload_profile(app)
                field_label = payload.get("label", "").lower()
                attachments_path = attachments_dir()
                candidates = []
                if attachments_path.exists():
                    for entry in attachments_path.rglob("*"):
                        if not entry.is_file():
                            continue
                        # Simple matching: filename contains field label keywords
                        name_lower = entry.name.lower()
                        if any(kw in name_lower for kw in field_label.split()) or not field_label:
                            stat = entry.stat()
                            candidates.append({
                                "path": str(entry),
                                "name": entry.name,
                                "size_bytes": stat.st_size,
                                "mime_type": None,
                                "modified_at": str(stat.st_mtime),
                            })
                proposed = candidates[0] if candidates else None
                response = {
                    "proposed_file": proposed,
                    "alternatives": candidates[1:5],
                    "requires_confirmation": True,
                }
                await websocket.send_json(envelope("file.upload.propose", request_id, **response))
            except Exception:
                await websocket.send_json(envelope("file.upload.propose", request_id, proposed_file=None, alternatives=[], requires_confirmation=True))
            return

        if message_type == "attachments.list":
            # List files in the attachments directory
            try:
                extensions = set(payload.get("extensions") or [])
                attachments_path = attachments_dir()
                files = []
                if attachments_path.exists():
                    for entry in attachments_path.rglob("*"):
                        if not entry.is_file():
                            continue
                        if extensions and entry.suffix.lower() not in extensions:
                            continue
                        stat = entry.stat()
                        files.append({
                            "path": str(entry),
                            "name": entry.name,
                            "size_bytes": stat.st_size,
                            "mime_type": None,
                            "modified_at": str(stat.st_mtime),
                        })
                await websocket.send_json(envelope("attachments.list", request_id, files=files))
            except Exception as e:
                await websocket.send_json(envelope("error", request_id, error=str(e)))
            return

        if message_type == "documents.list":
            # List allowed document folders from profile
            try:
                profile = _reload_profile(app)
                folders = []
                for doc in profile.documents:
                    doc_path = Path(doc.get("path", "")).expanduser()
                    if doc_path.exists():
                        folders.append({
                            "path": str(doc_path),
                            "label": doc.get("label", doc_path.name),
                            "granted": True,
                        })
                await websocket.send_json(envelope("documents.list", request_id, folders=folders))
            except Exception as e:
                await websocket.send_json(envelope("error", request_id, error=str(e)))
            return

        if message_type == "document.read":
            # Read a document from allowed folders and return content
            try:
                profile = _reload_profile(app)
                requested_path = Path(payload.get("path", "")).expanduser()
                
                # Check if path is under an allowed document folder
                allowed = False
                for doc in profile.documents:
                    doc_path = Path(doc.get("path", "")).expanduser()
                    try:
                        requested_path.relative_to(doc_path)
                        allowed = True
                        break
                    except ValueError:
                        continue
                
                if not allowed:
                    await websocket.send_json(envelope("error", request_id, error="Path not in allowed document folders"))
                    return
                
                if not requested_path.exists() or not requested_path.is_file():
                    await websocket.send_json(envelope("error", request_id, error="File not found"))
                    return
                
                # Read file content (simple text extraction)
                content = ""
                mime_type = "text/plain"
                suffix = requested_path.suffix.lower()
                
                if suffix in {".txt", ".md", ".json", ".yaml", ".yml", ".csv", ".xml", ".html"}:
                    try:
                        content = requested_path.read_text(encoding="utf-8")
                    except UnicodeDecodeError:
                        content = "[Binary file - cannot display as text]"
                elif suffix == ".pdf":
                    # Try to extract text from PDF
                    try:
                        import pdfplumber
                        with pdfplumber.open(requested_path) as pdf:
                            pages = [page.extract_text() for page in pdf.pages]
                            content = "\n".join(filter(None, pages))
                        mime_type = "application/pdf"
                    except ImportError:
                        content = "[PDF file - pdfplumber not installed]"
                    except Exception as e:
                        content = f"[Error reading PDF: {e}]"
                else:
                    content = f"[Unsupported file type: {suffix}]"
                
                response = {
                    "path": str(requested_path),
                    "name": requested_path.name,
                    "size_bytes": requested_path.stat().st_size,
                    "mime_type": mime_type,
                    "content": content[:50000],  # Limit content size
                    "truncated": len(content) > 50000,
                }
                await websocket.send_json(envelope("document.read", request_id, **response))
            except Exception as e:
                await websocket.send_json(envelope("error", request_id, error=str(e)))
            return

        # --- Stage 2: Doctor/CLI ---

        if message_type == "doctor":
            runtimes = detect_runtimes(include_cloud=True)
            manager = app.state.model_manager
            models = manager.list_models()
            default = manager.get_default_model()
            try:
                profile = _reload_profile(app)
                profile_info = {"facts": len(profile.facts), "warnings": len(profile.warnings), "path": str(profile.path)}
            except ProfileError:
                profile_info = {"facts": 0, "warnings": 0, "path": str(profile_path())}

            response = DoctorResponse(
                daemon={"version": __version__, "data_dir": str(data_dir())},
                profile=profile_info,
                model={
                    "default": default.__dict__ if default else None,
                    "total_models": len(models),
                    "total_size_mb": round(manager.total_size_bytes() / 1024 / 1024, 1),
                },
                runtime={"runtimes": [r.__dict__ for r in runtimes]},
                audit={"path": str(audit_db_path())},
            )
            await websocket.send_json(envelope("doctor", request_id, **response.model_dump()))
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
