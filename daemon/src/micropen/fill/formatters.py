"""Small, deterministic value formatters.

No model runs here. These rules must stay easy to read and easy to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

import pycountry

from ..profile.registry import normalize

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_TOKEN_RE = re.compile(r"YYYY|AAAA|YY|AA|MM|DD|JJ|MM|M|D", re.IGNORECASE)


@dataclass(frozen=True)
class DateFormatInfo:
    value: str
    format_label: str
    source: str
    inferred: bool = False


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


def _token_spec(token: str) -> tuple[str, str] | None:
    upper = token.upper()
    if upper in {"YYYY", "AAAA"}:
        return "%Y", "YYYY"
    if upper in {"YY", "AA"}:
        return "%y", "YY"
    if upper in {"MM", "M"}:
        return "%m", "MM" if upper == "MM" else "M"
    if upper in {"DD", "D", "JJ"}:
        return "%d", "DD" if upper in {"DD", "JJ"} else "D"
    return None


def _format_from_placeholder(placeholder: str) -> tuple[str, str] | None:
    text = (placeholder or "").strip()
    if not text:
        return None
    matches = list(DATE_TOKEN_RE.finditer(text))
    if len(matches) < 3:
        return None
    # Ignore tokens embedded in ordinary words (e.g. "Date of birth").
    specs: list[tuple[int, int, str, str]] = []
    for match in matches:
        token = match.group(0)
        if match.start() > 0 and text[match.start() - 1].isalnum():
            continue
        if match.end() < len(text) and text[match.end()].isalnum():
            continue
        spec = _token_spec(token)
        if spec:
            specs.append((match.start(), match.end(), spec[0], spec[1]))
    if len(specs) != 3:
        return None
    # Require one year, one month and one day token.
    strftime_parts: list[str] = []
    label_parts: list[str] = []
    cursor = 0
    for start, end, code, label in specs:
        if start < cursor:
            return None
        strftime_parts.append(text[cursor:start])
        label_parts.append(text[cursor:start])
        strftime_parts.append(code)
        label_parts.append(label)
        cursor = end
    strftime_parts.append(text[cursor:])
    label_parts.append(text[cursor:])
    if not (any(code == "%Y" or code == "%y" for _, _, code, _ in specs)
            and any(code == "%m" for _, _, code, _ in specs)
            and any(code == "%d" for _, _, code, _ in specs)):
        return None
    return "".join(strftime_parts), "".join(label_parts).upper().strip()


def _format_from_pattern(pattern: str, locale: str) -> tuple[str, str] | None:
    text = (pattern or "").strip()
    if not text:
        return None
    token_re = re.compile(
        r"(?:\\d|\[0-9\]|\[\\d\])(?:\{([1-4])\}|\\d|\+)?",
        re.IGNORECASE,
    )
    matches = list(token_re.finditer(text))
    if len(matches) != 3:
        return None
    widths: list[int] = []
    for match in matches:
        raw = match.group(0)
        quant = match.group(1)
        if quant:
            widths.append(int(quant))
        elif raw.count("d") + raw.count("D") >= 2 or raw.count("9") >= 2:
            widths.append(2)
        else:
            widths.append(1)
    separators = [text[matches[i].end():matches[i + 1].start()] for i in range(2)]
    if len(set(separators)) != 1:
        return None
    sep = separators[0]
    if len(sep) == 2 and sep.startswith("\\"):
        sep = sep[1]
    if len(sep) != 1 or sep.isalnum():
        return None
    if widths[0] == 4:
        order = ("Y", "M", "D")
    elif widths[2] == 4:
        language = (locale or "").casefold()
        if sep == "." or not language.startswith("en-us"):
            order = ("D", "M", "Y")
        else:
            order = ("M", "D", "Y")
    else:
        return None
    codes = {"Y": "%Y" if 4 in widths else "%y", "M": "%m", "D": "%d"}
    labels = {"Y": "YYYY" if 4 in widths else "YY", "M": "MM", "D": "DD"}
    fmt = sep.join(codes[item] for item in order)
    label = sep.join(labels[item] for item in order)
    return fmt, label


def format_date_info(
    value: object,
    input_type: str,
    locale: str,
    placeholder: str = "",
    pattern: str = "",
) -> DateFormatInfo | None:
    parsed = parse_date(value)
    if parsed is None:
        return None
    if (input_type or "").casefold() == "date":
        return DateFormatInfo(parsed.isoformat(), "YYYY-MM-DD", "date input", False)

    placeholder_format = _format_from_placeholder(placeholder)
    if placeholder_format:
        fmt, label = placeholder_format
        return DateFormatInfo(parsed.strftime(fmt), label, "placeholder", True)

    pattern_format = _format_from_pattern(pattern, locale)
    if pattern_format:
        fmt, label = pattern_format
        return DateFormatInfo(parsed.strftime(fmt), label, "pattern", True)

    language = (locale or "").casefold()
    if language.startswith("en-us"):
        return DateFormatInfo(parsed.strftime("%m/%d/%Y"), "MM/DD/YYYY", "locale", False)
    if language.startswith(("en-gb", "en-au", "en-nz", "en-ie")):
        return DateFormatInfo(parsed.strftime("%d/%m/%Y"), "DD/MM/YYYY", "locale", False)
    return DateFormatInfo(parsed.isoformat(), "YYYY-MM-DD", "locale", False)


def format_date(
    value: object,
    input_type: str,
    locale: str,
    placeholder: str = "",
    pattern: str = "",
) -> str | None:
    info = format_date_info(value, input_type, locale, placeholder, pattern)
    return info.value if info else None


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
