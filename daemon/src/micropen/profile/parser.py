"""Read and validate ``profile.md`` files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .schema import Fact, Profile, SCHEMA_PREFIX, SENSITIVITY_LEVELS

RESERVED_TOP_LEVEL = {"schema", "locale", "choice_maps", "documents", "updated", "_meta"}


class ProfileError(ValueError):
    """Raised when a profile cannot be read."""


def load_profile(path: Path) -> Profile:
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

    schema = str(raw.get("schema", "micro-pen/profile@1"))
    if not schema.startswith(SCHEMA_PREFIX):
        raise ProfileError(f"Unsupported profile schema: {schema}")
    locale = str(raw.get("locale", "en-GB"))

    warnings: list[str] = []
    facts: dict[str, Fact] = {}
    for key, value in raw.items():
        if key in RESERVED_TOP_LEVEL:
            continue
        _walk(str(key), value, facts, warnings, "profile.md")

    choice_maps = _parse_choice_maps(raw.get("choice_maps"), warnings)
    documents = _parse_documents(raw.get("documents"), warnings)

    mtime = path.stat().st_mtime
    return Profile(
        path=path,
        schema=schema,
        locale=locale,
        facts=facts,
        choice_maps=choice_maps,
        documents=documents,
        body=body,
        mtime=mtime,
        warnings=warnings,
    )


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.lstrip("\ufeff")
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ProfileError("Profile must start with a '---' YAML frontmatter block")
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            frontmatter = "".join(lines[1:index])
            body = "".join(lines[index + 1 :])
            try:
                data = yaml.safe_load(frontmatter) if frontmatter.strip() else {}
            except yaml.YAMLError as exc:
                raise ProfileError(f"Invalid YAML in profile frontmatter: {exc}") from exc
            return (data or {}), body
    raise ProfileError("Profile frontmatter is not closed with '---'")


def _walk(
    key: str,
    node: Any,
    facts: dict[str, Fact],
    warnings: list[str],
    source: str,
) -> None:
    if isinstance(node, dict):
        if "value" in node:
            facts[key] = _fact_from_mapping(key, node, warnings, source)
            return
        if not node:
            return
        for child_key, child_value in node.items():
            _walk(f"{key}.{child_key}", child_value, facts, warnings, source)
        return

    # Scalars and lists (including lists of structured rows) stay as one fact
    # for now. Repeatable sections get their own schema later.
    facts[key] = Fact(key=key, value=node, source=source)


def _fact_from_mapping(
    key: str,
    node: dict[str, Any],
    warnings: list[str],
    default_source: str,
) -> Fact:
    sensitivity = node.get("sensitivity")
    if sensitivity is not None and sensitivity not in SENSITIVITY_LEVELS:
        warnings.append(f"{key}: unknown sensitivity '{sensitivity}', using low")
        sensitivity = "low"
    confidence = node.get("confidence", 1.0)
    try:
        confidence = float(confidence)
    except (TypeError, ValueError):
        warnings.append(f"{key}: confidence is not a number, using 1.0")
        confidence = 1.0
    confirm = node.get("confirm", "never")
    if confirm not in {"never", "each_use"}:
        warnings.append(f"{key}: unknown confirm value '{confirm}', using never")
        confirm = "never"
    return Fact(
        key=key,
        value=node.get("value"),
        source=str(node.get("source", default_source)),
        confidence=confidence,
        sensitivity=sensitivity,
        confirm=confirm,
        inferred=bool(node.get("inferred", False)),
    )


def _parse_choice_maps(raw: Any, warnings: list[str]) -> dict[str, dict[str, list[str]]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        warnings.append("choice_maps must be a mapping")
        return {}
    result: dict[str, dict[str, list[str]]] = {}
    for map_name, mapping in raw.items():
        if not isinstance(mapping, dict):
            warnings.append(f"choice_maps.{map_name} must be a mapping")
            continue
        values: dict[str, list[str]] = {}
        for canonical, labels in mapping.items():
            if isinstance(labels, str):
                values[str(canonical)] = [labels]
            elif isinstance(labels, list):
                values[str(canonical)] = [str(label) for label in labels]
            else:
                warnings.append(f"choice_maps.{map_name}.{canonical} must be a string or list")
        result[str(map_name)] = values
    return result


def _parse_documents(raw: Any, warnings: list[str]) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        warnings.append("documents must be a list")
        return []
    documents: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            warnings.append(f"documents[{index}] must be a mapping")
            continue
        if not item.get("path"):
            warnings.append(f"documents[{index}] has no path")
        documents.append(item)
    return documents
