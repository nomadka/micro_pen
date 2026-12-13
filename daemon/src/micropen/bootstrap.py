"""First-run helpers: create the profile from a bundled template."""

from __future__ import annotations

import os
from importlib.resources import files
from pathlib import Path

from .paths import profile_path


class BootstrapError(RuntimeError):
    pass


def ensure_profile(
    path: Path | None = None,
    *,
    demo: bool = False,
    force: bool = False,
) -> Path:
    target = Path(path) if path else profile_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        return target

    resource_name = "profile_demo.md" if demo else "profile_template.md"
    resource = files("micropen.data").joinpath(resource_name)
    text = resource.read_text(encoding="utf-8")
    temporary = target.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    if os.name == "posix":
        try:
            temporary.chmod(0o600)
        except OSError:
            pass
    os.replace(temporary, target)
    return target


def profile_exists(path: Path | None = None) -> bool:
    target = Path(path) if path else profile_path()
    return target.is_file()
