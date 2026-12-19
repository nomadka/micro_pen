"""Update facts in the Markdown profile without changing its body.

Writes are atomic and keep existing metadata (source, sensitivity, confirm)
when a known fact is stored as a mapping.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

from .parser import ProfileError, load_profile, split_frontmatter
from .schema import Profile

RESERVED_KEYS = {"schema", "locale", "choice_maps", "documents", "updated", "_meta"}


def set_fact(path: Path, key: str, value: object) -> Profile:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ProfileError(f"Profile not found: {path}") from exc
    except OSError as exc:
        raise ProfileError(f"Cannot read profile: {path} ({exc})") from exc

    raw, body = split_frontmatter(text)
    if not isinstance(raw, dict):
        raise ProfileError("Profile frontmatter must be a YAML mapping")

    raw_key = str(key).strip()
    parts = raw_key.split(".") if raw_key else []
    if not parts or any(not part for part in parts) or parts[0] in RESERVED_KEYS:
        raise ProfileError(f"Cannot set profile key: {key}")
    if any(not part.replace("_", "").replace("-", "").isalnum() for part in parts):
        raise ProfileError(f"Invalid profile key: {key}")

    node = raw
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict) or "value" in child:
            child = {}
            node[part] = child
        node = child

    leaf = parts[-1]
    existing = node.get(leaf)
    if isinstance(existing, dict) and "value" in existing:
        existing["value"] = value
    else:
        node[leaf] = value

    frontmatter = yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)
    new_text = f"---\n{frontmatter}---\n{body}"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(new_text, encoding="utf-8")
    if os.name == "posix":
        try:
            temporary.chmod(path.stat().st_mode & 0o777)
        except OSError:
            pass
    os.replace(temporary, path)
    return load_profile(path)
