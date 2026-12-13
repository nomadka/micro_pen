"""Small, deterministic value formatters.

No model runs here. These rules must stay easy to read and easy to test.
"""

from __future__ import annotations

import re
from datetime import date, datetime

import pycountry

from ..profile.registry import normalize

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def format_date(value: object, input_type: str, locale: str) -> str | None:
    parsed = parse_date(value)
    if parsed is None:
        return None
    if (input_type or "").casefold() == "date":
        return parsed.isoformat()
    language = (locale or "").casefold()
    if language.startswith("en-us"):
        return parsed.strftime("%m/%d/%Y")
    if language.startswith(("en-gb", "en-au", "en-nz", "en-ie")):
        return parsed.strftime("%d/%m/%Y")
    return parsed.isoformat()


def is_valid_email(value: str) -> bool:
    return bool(EMAIL_RE.match((value or "").strip()))


def country_info(value: object) -> "pycountry.db.Country | None":
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if len(text) == 2:
            found = pycountry.countries.get(alpha_2=text.upper())
        elif len(text) == 3:
            found = pycountry.countries.get(alpha_3=text.upper())
        else:
            found = pycountry.countries.get(name=text)
    except (KeyError, LookupError):
        found = None
    if found is None:
        try:
            found = pycountry.countries.lookup(text)
        except LookupError:
            found = None
    return found


def country_candidates(value: object) -> list[str]:
    info = country_info(value)
    if info is None:
        text = str(value or "").strip()
        return [text] if text else []
    candidates = [info.alpha_2, info.alpha_3, info.name]
    for attribute in ("official_name", "common_name"):
        extra = getattr(info, attribute, None)
        if extra:
            candidates.append(extra)
    seen: set[str] = set()
    result: list[str] = []
    for candidate in candidates:
        key = normalize(candidate)
        if key and key not in seen:
            seen.add(key)
            result.append(candidate)
    return result


def format_country(value: object, field_label: str = "") -> str:
    info = country_info(value)
    if info is None:
        return str(value or "").strip()
    if "code" in normalize(field_label):
        return info.alpha_2
    return info.name
