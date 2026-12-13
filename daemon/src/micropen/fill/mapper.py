"""Deterministic field mapping.

Tier 0: HTML autocomplete tokens.
Tier 1: exact field ``name``/``id`` aliases.
Tier 2: label synonyms from the registry.
Tier 3 (later): embeddings, then a local model.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal

from ..profile.registry import (
    IDENTIFIER_ALIASES,
    Registry,
    autocomplete_key,
    normalize,
    normalize_identifier,
)
from ..profile.schema import Profile
from ..protocol import FieldSnapshot, FillPlan, Option, PageSnapshot, Proposal, Unresolved
from .choices import merged_choice_maps
from .formatters import (
    country_candidates,
    format_country,
    format_date,
    is_valid_email,
)

SENSITIVITY_RANK = {"low": 0, "medium": 1, "high": 2}
HIGH_RISK = re.compile(
    r"\b("
    r"password|passcode|card number|credit card|debit card|cvv|cvc|"
    r"card expiry|expiry date|iban|account number|routing number|sort code|"
    r"ssn|social security|national insurance|tax id|passport number|"
    r"driving licence|driving license|licence number|license number"
    r")\b",
    re.IGNORECASE,
)
CONSENT = re.compile(
    r"\b(i agree|agree to|terms and conditions|privacy policy|consent|certify|declare|acknowledge)\b",
    re.IGNORECASE,
)
GENERIC_LABELS = {
    "name",
    "title",
    "address",
    "email",
    "e mail",
    "phone",
    "telephone",
    "date",
    "country",
    "state",
    "city",
    "code",
}


class Mapper:
    def __init__(self, profile: Profile, registry: Registry | None = None):
        self.profile = profile
        self.registry = registry or Registry.load()
        self.choice_maps = merged_choice_maps(profile)
        self.values = self._collect_values()

    def _collect_values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for key, fact in self.profile.facts.items():
            if not fact.is_empty:
                values[key] = fact.as_text()
        full_name = self.profile.full_name()
        if full_name:
            values["identity.name.full"] = full_name
        about = self.profile.about
        if about:
            values["profile.about"] = about
        return values

    # -- public ----------------------------------------------------------

    def plan(self, snapshot: PageSnapshot) -> FillPlan:
        proposals: list[Proposal] = []
        unresolved: list[Unresolved] = []

        for field in snapshot.fields:
            if field.disabled or field.read_only:
                continue

            refusal = self._refusal(field)
            if refusal:
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason=refusal,
                    )
                )
                continue

            key, match_confidence, note = self._infer_key(field)
            if key is None:
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason="I could not match this field to your profile.",
                    )
                )
                continue

            proposal, reason = self._propose(field, key, match_confidence, note)
            if proposal is not None:
                proposals.append(proposal)
            else:
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason=reason or "No matching value in your profile.",
                    )
                )

        return FillPlan(
            url=snapshot.url,
            title=snapshot.title,
            proposals=proposals,
            unresolved=unresolved,
            profile_schema=self.profile.schema,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )

    # -- inference -------------------------------------------------------

    def _infer_key(self, field: FieldSnapshot) -> tuple[str | None, float, str]:
        label = (field.label or "").strip()
        identifier = field.name or field.element_id or ""

        auto = autocomplete_key(field.autocomplete)
        if auto:
            return auto, 1.0, f"autocomplete '{field.autocomplete}'"

        ident_key = self._identifier_key(identifier)
        label_match = self.registry.match(label) if label else None

        if label_match and ident_key and label_match.key != ident_key:
            if normalize(label) in GENERIC_LABELS:
                return ident_key, 0.9, f"field name '{identifier}'"

        if label_match:
            key = label_match.key
            if (
                key == "identity.gender"
                and normalize(label) == "sex"
                and self.profile.has("identity.sex_at_birth")
            ):
                key = "identity.sex_at_birth"
            return key, label_match.confidence, f"label '{label_match.phrase}'"

        if ident_key:
            return ident_key, 0.85, f"field name '{identifier}'"

        for candidate in (field.placeholder, identifier):
            if not candidate:
                continue
            match = self.registry.match(candidate)
            if match:
                return match.key, 0.75, f"text '{candidate}'"

        return None, 0.0, ""

    def _identifier_key(self, identifier: str) -> str | None:
        normalized = normalize_identifier(identifier)
        if not normalized:
            return None
        return IDENTIFIER_ALIASES.get(normalized)

    # -- proposal --------------------------------------------------------

    def _propose(
        self,
        field: FieldSnapshot,
        key: str,
        match_confidence: float,
        note: str,
    ) -> tuple[Proposal | None, str | None]:
        fact = self.profile.fact(key)
        field_def = self.registry.get(key)
        raw_value = self.values.get(key, "")
        if not raw_value:
            return None, f"Your profile has no value for '{field_def.label if field_def else key}'."

        sensitivity = self._sensitivity(key, fact)
        requires_confirmation = sensitivity == "high" or (fact is not None and fact.confirm == "each_use")

        aliases = self._aliases(key, raw_value)

        if field.kind == "select":
            option, option_confidence = self._match_select(field, key, aliases)
            if option is None:
                return None, self._no_option_reason(field, raw_value)
            return (
                self._proposal(
                    field,
                    key,
                    option.value,
                    "select_option",
                    option.label,
                    match_confidence,
                    option_confidence,
                    sensitivity,
                    requires_confirmation,
                    note,
                ),
                None,
            )

        if field.kind == "radio":
            option, option_confidence = self._match_option(field.options, aliases)
            if option is None:
                return None, self._no_option_reason(field, raw_value)
            return (
                self._proposal(
                    field,
                    key,
                    option.value,
                    "choose_radio",
                    option.label,
                    match_confidence,
                    option_confidence,
                    sensitivity,
                    requires_confirmation,
                    note,
                ),
                None,
            )

        # Text-like inputs.
        value = raw_value
        if key == "identity.date_of_birth" or (field_def and field_def.type == "date"):
            formatted = format_date(raw_value, field.kind, self.profile.locale)
            if formatted is None:
                return None, "The date in your profile could not be read."
            value = formatted
        elif key == "address.country" or (field_def and field_def.type == "country"):
            value = format_country(raw_value, field.label)
        elif field_def and field_def.choice_map:
            value = aliases[0] if aliases else raw_value
        elif (field_def and field_def.type == "email") or field.kind == "email":
            if not is_valid_email(raw_value):
                return None, "The email in your profile does not look valid."

        if field.max_length and len(value) > field.max_length:
            return None, f"The value is longer than this field allows ({field.max_length} characters)."

        return (
            self._proposal(
                field,
                key,
                value,
                "set_value",
                None,
                match_confidence,
                1.0,
                sensitivity,
                requires_confirmation,
                note,
            ),
            None,
        )

    def _proposal(
        self,
        field: FieldSnapshot,
        key: str,
        value: str,
        action: Literal["set_value", "select_option", "choose_radio"],
        option_label: str | None,
        match_confidence: float,
        value_confidence: float,
        sensitivity: str,
        requires_confirmation: bool,
        note: str,
    ) -> Proposal:
        fact = self.profile.fact(key)
        fact_confidence = fact.confidence if fact is not None else 1.0
        return Proposal(
            field_id=field.id,
            label=self._label(field),
            key=key,
            value=value,
            action=action,
            option_label=option_label,
            source=f"profile:{key}",
            confidence=round(min(match_confidence, value_confidence, fact_confidence), 2),
            sensitivity=sensitivity,
            requires_confirmation=requires_confirmation,
            notes=note or None,
        )

    # -- helpers ---------------------------------------------------------

    def _refusal(self, field: FieldSnapshot) -> str | None:
        haystack = " ".join(part for part in (field.label, field.name, field.placeholder) if part)
        if field.kind == "file":
            return "File uploads are not supported yet (coming in stage 2)."
        if HIGH_RISK.search(haystack) or field.kind == "password":
            return "Blocked for safety. micro pen never fills passwords or payment details."
        if field.kind == "checkbox":
            return "Checkboxes always need your decision."
        if field.kind in {"radio", "select"} and CONSENT.search(haystack):
            return "Consent must be given by you, not by the agent."
        return None

    def _aliases(self, key: str, raw_value: str) -> list[str]:
        field_def = self.registry.get(key)
        if field_def is None or not field_def.choice_map:
            return [raw_value]
        canonical = str(raw_value).strip().casefold()
        mapping = self.choice_maps.get(field_def.choice_map, {})
        aliases = mapping.get(canonical, [])
        return [*aliases, raw_value]

    def _match_select(
        self, field: FieldSnapshot, key: str, aliases: list[str]
    ) -> tuple[Option | None, float]:
        if key == "address.country":
            country_aliases = country_candidates(aliases[-1] if aliases else "")
            return self._match_option(field.options, country_aliases)
        return self._match_option(field.options, aliases)

    def _match_option(
        self, options: list[Option], aliases: list[str]
    ) -> tuple[Option | None, float]:
        desired = [normalize(alias) for alias in aliases if alias]
        desired = [item for item in desired if item]
        if not desired:
            return None, 0.0

        usable = [
            option
            for option in options
            if not (option.value == "" and not option.label.strip())
        ]
        for option in usable:
            if option.value == "":
                continue
            value_key = normalize(option.value)
            label_key = normalize(option.label)
            if value_key in desired or label_key in desired:
                return option, 1.0

        # Substring in one direction only: "United Kingdom" may be a prefix of
        # a longer official name, but "Male" must never match "Female".
        for option in usable:
            if option.value == "":
                continue
            label_key = normalize(option.label)
            for wanted in desired:
                if len(wanted) >= 3 and wanted in label_key:
                    return option, 0.8

        # Two shared words is a safe signal ("United Kingdom" vs a long
        # official country name).
        for option in usable:
            if option.value == "":
                continue
            label_tokens = set(normalize(option.label).split())
            for wanted in desired:
                wanted_tokens = set(wanted.split())
                if len(wanted_tokens & label_tokens) >= 2:
                    return option, 0.75

        return None, 0.0

    def _no_option_reason(self, field: FieldSnapshot, raw_value: str) -> str:
        if field.kind == "select":
            return f"None of the dropdown options matches '{raw_value}'."
        return f"None of the choices matches '{raw_value}'."

    def _sensitivity(self, key: str, fact: object | None) -> str:
        level = "low"
        field_def = self.registry.get(key)
        if field_def is not None:
            level = field_def.sensitivity
        fact_level = getattr(fact, "sensitivity", None)
        if fact_level in SENSITIVITY_RANK and SENSITIVITY_RANK[fact_level] > SENSITIVITY_RANK.get(level, 0):
            level = fact_level
        return level

    @staticmethod
    def _label(field: FieldSnapshot) -> str:
        return field.label or field.placeholder or field.name or field.element_id or field.id
