"""The canonical field registry.

Every value micro pen knows how to fill has a stable key such as
``identity.name.given``. The registry defines how labels on real pages map to
those keys, how sensitive each key is, and which choice map it uses.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from importlib.resources import files
from typing import Iterable

import yaml

# Labels that make a generic word unsafe to map. For example "Company name"
# must never be filled with the user's personal name.
CONTEXT_BLOCKERS: dict[str, tuple[str, ...]] = {
    "identity": (
        "emergency",
        "guardian",
        "spouse",
        "father",
        "mother",
        "parent",
        "reference",
        "referee",
        "company",
        "employer",
        "organization",
        "organisation",
        "school",
        "college",
        "university",
        "user",
        "username",
        "file",
        "event",
        "product",
        "card",
        "account",
        "project",
        "pet",
        "maiden",
        "beneficiary",
        "witness",
        "institution",
        "course",
        "qualification",
        "degree",
    ),
    "contact": (
        "emergency",
        "reference",
        "referee",
        "company",
        "employer",
        "organization",
        "organisation",
        "guardian",
        "work",
        "office",
    ),
    "address": (
        "company",
        "employer",
        "organization",
        "organisation",
        "bank",
        "billing contact",
    ),
    "work": (
        "emergency",
        "reference",
        "referee",
        "father",
        "mother",
        "spouse",
        "guardian",
    ),
}

SOCIAL_BLOCKERS = (
    "linkedin",
    "github",
    "twitter",
    "facebook",
    "instagram",
    "x com",
    "youtube",
    "tiktok",
)


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    type: str = "text"
    sensitivity: str = "low"
    synonyms: tuple[str, ...] = ()
    choice_map: str | None = None


@dataclass(frozen=True)
class Match:
    key: str
    confidence: float
    phrase: str
    field: FieldDef


def normalize(value: str) -> str:
    """Lowercase, strip accents and collapse punctuation to single spaces."""

    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.casefold()
    value = value.replace("_", " ").replace("-", " ")
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)", re.UNICODE)


class Registry:
    def __init__(self, fields: Iterable[FieldDef]):
        self.fields: dict[str, FieldDef] = {item.key: item for item in fields}
        pairs: list[tuple[str, FieldDef]] = []
        for item in self.fields.values():
            for synonym in item.synonyms:
                normalized = normalize(synonym)
                if normalized:
                    pairs.append((normalized, item))
        # Longest phrases win: "first name" must beat "name".
        pairs.sort(key=lambda pair: (len(pair[0].split()), len(pair[0])), reverse=True)
        self._pairs = pairs
        self._exact: dict[str, FieldDef] = {}
        for phrase, item in pairs:
            self._exact.setdefault(phrase, item)

    @classmethod
    def load(cls) -> "Registry":
        resource = files("micropen.data").joinpath("fields.yaml")
        data = yaml.safe_load(resource.read_text(encoding="utf-8")) or {}
        fields = []
        for item in data.get("fields", []):
            fields.append(
                FieldDef(
                    key=str(item["key"]),
                    label=str(item.get("label", item["key"])),
                    type=str(item.get("type", "text")),
                    sensitivity=str(item.get("sensitivity", "low")),
                    synonyms=tuple(str(s) for s in item.get("synonyms", [])),
                    choice_map=item.get("choice_map"),
                )
            )
        return cls(fields)

    def get(self, key: str) -> FieldDef | None:
        return self.fields.get(key)

    def match(self, text: str) -> Match | None:
        """Find the best canonical key for a field label / name / placeholder."""

        normalized = normalize(text)
        if not normalized:
            return None

        candidates: list[tuple[float, str, FieldDef]] = []
        for phrase, item in self._pairs:
            if phrase == normalized:
                candidates.append((1.0, phrase, item))
                continue
            if _phrase_pattern(phrase).search(normalized):
                # A phrase that covers most of the label is more trustworthy.
                coverage = len(phrase) / max(len(normalized), 1)
                confidence = 0.95 if coverage >= 0.6 else 0.85
                candidates.append((confidence, phrase, item))

        filtered = [c for c in candidates if not _blocked(c[2].key, normalized)]
        if not filtered:
            return None

        filtered.sort(key=lambda c: (c[0], len(c[1].split()), len(c[1])), reverse=True)
        best_score, best_phrase, best_field = filtered[0]

        # If two different keys tie on the same phrase, refuse to guess.
        tied = {
            c[2].key
            for c in filtered
            if c[0] == best_score and c[1] == best_phrase
        }
        if len(tied) > 1:
            return None
        return Match(key=best_field.key, confidence=best_score, phrase=best_phrase, field=best_field)


def _blocked(key: str, normalized_text: str) -> bool:
    group = key.split(".", 1)[0]
    for blocker in CONTEXT_BLOCKERS.get(group, ()):
        if _phrase_pattern(blocker).search(normalized_text):
            return True
    if key == "contact.website" and any(blocker in normalized_text for blocker in SOCIAL_BLOCKERS):
        return True
    if key == "identity.honorific" and (
        "job" in normalized_text or "position" in normalized_text or "role" in normalized_text
    ):
        return True
    return False


# HTML autocomplete tokens are the cheapest and most reliable signal.
AUTOCOMPLETE_MAP: dict[str, str] = {
    "name": "identity.name.full",
    "given-name": "identity.name.given",
    "additional-name": "identity.name.middle",
    "family-name": "identity.name.family",
    "honorific-prefix": "identity.honorific",
    "email": "contact.email",
    "tel": "contact.phone",
    "tel-national": "contact.phone",
    "street-address": "address.line1",
    "address-line1": "address.line1",
    "address-line2": "address.line2",
    "address-level1": "address.state",
    "address-level2": "address.city",
    "postal-code": "address.postcode",
    "country": "address.country",
    "country-name": "address.country",
    "bday": "identity.date_of_birth",
    "sex": "identity.gender",
    "organization": "work.current_employer",
    "organization-title": "work.current_title",
    "url": "contact.website",
}


def normalize_identifier(value: str) -> str:
    """Normalise a form ``name``/``id`` attribute, splitting camelCase."""

    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value or "")
    return normalize(value)


# Common machine names used by form builders when no visible label is present.
IDENTIFIER_ALIASES: dict[str, str] = {
    "fname": "identity.name.given",
    "firstname": "identity.name.given",
    "first name": "identity.name.given",
    "givenname": "identity.name.given",
    "given name": "identity.name.given",
    "lname": "identity.name.family",
    "lastname": "identity.name.family",
    "last name": "identity.name.family",
    "surname": "identity.name.family",
    "familyname": "identity.name.family",
    "family name": "identity.name.family",
    "mname": "identity.name.middle",
    "middlename": "identity.name.middle",
    "middle name": "identity.name.middle",
    "email": "contact.email",
    "emailaddress": "contact.email",
    "email address": "contact.email",
    "phone": "contact.phone",
    "phonenumber": "contact.phone",
    "phone number": "contact.phone",
    "tel": "contact.phone",
    "mobile": "contact.phone",
    "zip": "address.postcode",
    "zipcode": "address.postcode",
    "postalcode": "address.postcode",
    "postal code": "address.postcode",
    "postcode": "address.postcode",
    "dob": "identity.date_of_birth",
    "dateofbirth": "identity.date_of_birth",
    "date of birth": "identity.date_of_birth",
    "birthdate": "identity.date_of_birth",
    "gender": "identity.gender",
    "sex": "identity.gender",
    "address": "address.line1",
    "address1": "address.line1",
    "addressline1": "address.line1",
    "address line1": "address.line1",
    "address2": "address.line2",
    "addressline2": "address.line2",
    "address line2": "address.line2",
    "city": "address.city",
    "town": "address.city",
    "state": "address.state",
    "province": "address.state",
    "region": "address.state",
    "country": "address.country",
    "company": "work.current_employer",
    "organization": "work.current_employer",
    "employer": "work.current_employer",
    "jobtitle": "work.current_title",
    "position": "work.current_title",
    "role": "work.current_title",
    "aboutme": "profile.about",
    "bio": "profile.about",
}


def autocomplete_key(token: str) -> str | None:
    token = (token or "").strip().casefold()
    if not token:
        return None
    # Tokens may look like "shipping address-line1" or "section-blue email".
    parts = token.split()
    for part in reversed(parts):
        if part in AUTOCOMPLETE_MAP:
            return AUTOCOMPLETE_MAP[part]
    return None
