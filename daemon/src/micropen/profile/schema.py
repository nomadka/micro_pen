"""Profile data model.

A profile is a Markdown file with a YAML frontmatter block. Any scalar leaf is
a fact; a mapping with a ``value`` key is a fact with metadata. This keeps the
file pleasant to read and edit by hand while still carrying provenance.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

SCHEMA_PREFIX = "micro-pen/profile@"
SENSITIVITY_LEVELS = ("low", "medium", "high")


@dataclass
class Fact:
    key: str
    value: Any
    source: str = "profile.md"
    confidence: float = 1.0
    sensitivity: str | None = None
    confirm: str = "never"
    inferred: bool = False

    @property
    def is_empty(self) -> bool:
        return self.value is None or self.value == "" or self.value == [] or self.value == {}

    def as_text(self) -> str:
        if self.is_empty:
            return ""
        if isinstance(self.value, bool):
            return "Yes" if self.value else "No"
        if isinstance(self.value, (date, datetime)):
            return self.value.isoformat()
        if isinstance(self.value, (list, tuple)):
            return ", ".join(str(v) for v in self.value)
        return str(self.value)

    def as_bool(self) -> bool | None:
        if isinstance(self.value, bool):
            return self.value
        if isinstance(self.value, str):
            lowered = self.value.strip().casefold()
            if lowered in {"yes", "true", "1", "y"}:
                return True
            if lowered in {"no", "false", "0", "n"}:
                return False
        return None


@dataclass
class Profile:
    path: Path
    schema: str
    locale: str
    facts: dict[str, Fact]
    choice_maps: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    documents: list[dict[str, Any]] = field(default_factory=list)
    body: str = ""
    mtime: float = 0.0
    warnings: list[str] = field(default_factory=list)

    # -- lookups ---------------------------------------------------------

    def fact(self, key: str) -> Fact | None:
        return self.facts.get(key)

    def value(self, key: str, default: Any = None) -> Any:
        item = self.facts.get(key)
        if item is None or item.is_empty:
            return default
        return item.value

    def text(self, key: str, default: str = "") -> str:
        item = self.facts.get(key)
        if item is None:
            return default
        return item.as_text() or default

    def has(self, key: str) -> bool:
        item = self.facts.get(key)
        return item is not None and not item.is_empty

    def sensitivity(self, key: str, fallback: str = "low") -> str:
        item = self.facts.get(key)
        if item and item.sensitivity in SENSITIVITY_LEVELS:
            return item.sensitivity  # type: ignore[return-value]
        return fallback

    # -- derived values --------------------------------------------------

    def full_name(self) -> str:
        explicit = self.text("identity.name.full")
        if explicit:
            return explicit
        given = self.text("identity.name.given")
        middle = self.text("identity.name.middle")
        family = self.text("identity.name.family")
        suffix = self.text("identity.name.suffix")
        order = self.text("identity.name.order", "given-family")

        parts = [given, middle, family, suffix]
        if order == "family-given" and given and family:
            parts = [family, ",", given, middle, suffix]
            return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).replace(" ,", ",")
        return " ".join(p for p in parts if p).strip()

    @property
    def about(self) -> str:
        return _markdown_section(self.body, ("about me", "about you", "about"))

    def summary(self) -> dict[str, Any]:
        sections: dict[str, int] = {}
        for key in self.facts:
            section = key.split(".", 1)[0]
            sections[section] = sections.get(section, 0) + 1
        return {
            "path": str(self.path),
            "schema": self.schema,
            "locale": self.locale,
            "facts": len(self.facts),
            "sections": sections,
            "name": self.full_name() or None,
            "email": self.text("contact.email") or None,
            "warnings": list(self.warnings),
        }


def _markdown_section(body: str, names: tuple[str, ...]) -> str:
    """Return the text of the first matching Markdown section."""

    lines = body.splitlines()
    start: int | None = None
    level = 0
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not match:
            continue
        title = match.group(2).strip().strip(":").casefold()
        title = re.sub(r"\s+", " ", title)
        if title in names:
            start = index + 1
            level = len(match.group(1))
            break
    if start is None:
        return ""
    collected: list[str] = []
    for line in lines[start:]:
        heading = re.match(r"^(#{1,6})\s+", line)
        if heading and len(heading.group(1)) <= level:
            break
        collected.append(line)
    return "\n".join(collected).strip()
