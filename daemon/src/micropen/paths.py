"""Cross-platform locations for micro pen data.

The public API is deliberately tiny so that Windows, macOS and Linux behave the
same way. Tests and advanced users can redirect everything with
``MICRO_PEN_DATA_DIR`` or point to an existing profile with
``MICRO_PEN_PROFILE_DIR``.
"""

from __future__ import annotations

import os
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "micro-pen"


def data_dir() -> Path:
    """Return (and create) the private data directory."""

    override = os.environ.get("MICRO_PEN_DATA_DIR")
    raw = override if override else user_data_dir(APP_NAME, appauthor=False)
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    _harden(path)
    return path


def profile_dir() -> Path:
    """Return the directory containing the profile.

    Priority:
    1. MICRO_PEN_PROFILE_DIR (explicit user profile directory)
    2. MICRO_PEN_DATA_DIR (legacy, for backward compat)
    3. platformdirs default
    """
    override = os.environ.get("MICRO_PEN_PROFILE_DIR")
    if override:
        path = Path(override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        _harden(path)
        return path

    # Fall back to data_dir for backward compat
    return data_dir()


def _harden(path: Path) -> None:
    """Best-effort permission tightening on POSIX. No-op on Windows."""

    if os.name != "posix":
        return
    try:
        path.chmod(0o700)
    except OSError:
        pass


def profile_path() -> Path:
    """Return the profile.md path, using profile_dir() as base."""
    return profile_dir() / "profile.md"


def runtime_path() -> Path:
    return data_dir() / "runtime.json"


def audit_db_path() -> Path:
    return data_dir() / "audit.sqlite3"


def screenshots_dir() -> Path:
    path = data_dir() / "screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    """Directory for downloaded GGUF models."""
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
