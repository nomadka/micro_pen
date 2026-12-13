"""Runtime state: pairing token, chosen port, pid."""

from __future__ import annotations

import json
import os
import secrets
import socket
from datetime import datetime, timezone
from pathlib import Path

from .paths import runtime_path


def load_or_create_token() -> str:
    override = os.environ.get("MICRO_PEN_TOKEN")
    if override:
        return override
    path = runtime_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            token = data.get("token")
            if isinstance(token, str) and len(token) >= 16:
                return token
        except (OSError, ValueError):
            pass
    token = secrets.token_urlsafe(32)
    write_runtime(port=0, token=token)
    return token


def read_runtime() -> dict[str, object] | None:
    path = runtime_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_runtime(port: int, token: str) -> None:
    path = runtime_path()
    data = {
        "token": token,
        "port": port,
        "pid": os.getpid(),
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    if os.name == "posix":
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
    os.replace(temporary, path)


def find_free_port(preferred: int = 8765, attempts: int = 20) -> int:
    for port in range(preferred, preferred + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError(
        f"No free loopback port between {preferred} and {preferred + attempts - 1}."
    )
