"""Append-only local audit log.

Values are stored only for low/medium sensitivity fields. High-sensitivity
values are redacted here, but still shown in the review panel before filling.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from .paths import screenshots_dir
from .protocol import FillPlan, VerifyResult

MAX_SCREENSHOT_BYTES = 20 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AuditLog:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialise(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    origin TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    profile_schema TEXT NOT NULL DEFAULT '',
                    profile_hash TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'planned'
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL REFERENCES sessions(id),
                    at TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    field_id TEXT NOT NULL DEFAULT '',
                    field_key TEXT NOT NULL DEFAULT '',
                    sensitivity TEXT NOT NULL DEFAULT 'low',
                    detail TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS screenshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER REFERENCES sessions(id),
                    at TEXT NOT NULL,
                    path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    bytes INTEGER NOT NULL
                );
                """
            )

    def start_session(
        self,
        *,
        url: str,
        title: str,
        profile_schema: str,
        profile_path: Path | None,
    ) -> int:
        origin = ""
        try:
            parsed = urlparse(url)
            origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme else ""
        except ValueError:
            pass
        profile_hash = ""
        if profile_path and profile_path.is_file():
            digest = hashlib.sha256(profile_path.read_bytes()).hexdigest()
            profile_hash = digest[:16]
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO sessions (started_at, origin, url, title, profile_schema, profile_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_now(), origin, url, title, profile_schema, profile_hash),
            )
            return int(cursor.lastrowid)

    def record_plan(self, session_id: int, plan: FillPlan) -> None:
        with self._connect() as connection:
            for proposal in plan.proposals:
                redact = proposal.sensitivity == "high" or proposal.requires_confirmation
                detail = {
                    "label": proposal.label,
                    "source": proposal.source,
                    "confidence": proposal.confidence,
                    "value": None if redact else proposal.value,
                    "redacted": redact,
                }
                connection.execute(
                    """
                    INSERT INTO events (session_id, at, kind, field_id, field_key, sensitivity, detail)
                    VALUES (?, ?, 'proposal', ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        _now(),
                        proposal.field_id,
                        proposal.key,
                        proposal.sensitivity,
                        json.dumps(detail),
                    ),
                )
            for item in plan.unresolved:
                connection.execute(
                    """
                    INSERT INTO events (session_id, at, kind, field_id, field_key, detail)
                    VALUES (?, ?, 'unresolved', ?, '', ?)
                    """,
                    (
                        session_id,
                        _now(),
                        item.field_id,
                        json.dumps({"label": item.label, "reason": item.reason}),
                    ),
                )
            connection.execute(
                "UPDATE sessions SET status = 'planned' WHERE id = ?", (session_id,)
            )

    def record_verification(self, session_id: int, results: list[VerifyResult]) -> None:
        with self._connect() as connection:
            for result in results:
                connection.execute(
                    """
                    INSERT INTO events (session_id, at, kind, field_id, detail)
                    VALUES (?, ?, 'verification', ?, ?)
                    """,
                    (
                        session_id,
                        _now(),
                        result.field_id,
                        json.dumps({"ok": result.ok, "error": result.error}),
                    ),
                )
            connection.execute(
                "UPDATE sessions SET status = 'filled' WHERE id = ?", (session_id,)
            )

    def save_screenshot(self, session_id: int, data_url: str) -> dict[str, object]:
        if not data_url.startswith("data:image/png;base64,"):
            raise ValueError("Screenshot must be a PNG data URL")
        encoded = data_url.split(",", 1)[1]
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_SCREENSHOT_BYTES:
            raise ValueError("Screenshot is larger than the 20 MB limit")
        if not raw.startswith(PNG_MAGIC):
            raise ValueError("Screenshot is not a valid PNG")

        folder = screenshots_dir()
        name = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{session_id}-{uuid4().hex[:8]}.png"
        target = folder / name
        with self._connect() as connection:
            if not connection.execute(
                "SELECT 1 FROM sessions WHERE id = ?", (session_id,)
            ).fetchone():
                raise ValueError("Unknown audit session")
        target.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO screenshots (session_id, at, path, sha256, bytes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, _now(), f"screenshots/{name}", digest, len(raw)),
            )
            connection.execute(
                "UPDATE sessions SET status = 'screenshot' WHERE id = ?", (session_id,)
            )
            screenshot_id = int(cursor.lastrowid)
        return {
            "id": screenshot_id,
            "path": f"screenshots/{name}",
            "sha256": digest,
            "bytes": len(raw),
        }

    def recent_sessions(self, limit: int = 10) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, started_at, origin, title, status
                FROM sessions ORDER BY id DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
