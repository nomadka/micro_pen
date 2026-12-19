"""Deterministic field mapping with optional model assistance.

Tier 0: HTML autocomplete tokens.
Tier 1: exact field ``name``/``id`` aliases.
Tier 2: label synonyms from the registry, then saved custom answers.
Tier 3: local model for unresolved fields (stage 2).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Literal

from ..model import ModelClient, ModelError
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
    format_date_info,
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
    r"\b(i agree|agree to|accept the terms|terms and conditions|terms|privacy policy|privacy|consent|certify|declare|acknowledge|conditions)\b",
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
CRITICAL_KEYS = {
    "identity.name.full",
    "identity.name.given",
    "identity.name.family",
    "contact.email",
}


def _slug(value: str) -> str:
    normalized = normalize(value or "")
    slug = re.sub(r"\s+", "_", normalized).strip("_")[:60]
    return slug or "field"


class Mapper:
    def __init__(
        self,
        profile: Profile,
        registry: Registry | None = None,
        model_client: ModelClient | None = None,
    ):
        self.profile = profile
        self.registry = registry or Registry.load()
        self.choice_maps = merged_choice_maps(profile)
        self.values = self._collect_values()
        self._model_client = model_client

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
        field_required: dict[str, bool] = {}
        total_fields = 0
        skipped_optional = 0

        for field in snapshot.fields:
            if field.disabled or field.read_only:
                continue
            total_fields += 1
            required = bool(field.required)
            field_required[field.id] = required

            refusal = self._refusal(field)
            if refusal:
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason=refusal,
                        required=required,
                    )
                )
                continue

            key, match_confidence, note = self._infer_key(field)
            if key is None:
                if not required:
                    skipped_optional += 1
                    continue
                suggested = (
                    f"preferences.{_slug(field.label)}"
                    if field.kind == "checkbox"
                    else f"custom.{_slug(field.label)}"
                )
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason="I could not match this field to your profile.",
                        required=True,
                        key=suggested,
                        askable=True,
                        options=[option.label for option in field.options],
                    )
                )
                continue

            required = required or key in CRITICAL_KEYS
            field_required[field.id] = required
            raw_value = self.values.get(key, "")

            if not raw_value:
                if not required:
                    skipped_optional += 1
                    continue
                field_def = self.registry.get(key)
                unresolved.append(
                    Unresolved(
                        field_id=field.id,
                        label=self._label(field),
                        kind=field.kind,
                        reason=f"Your profile has no value for '{field_def.label if field_def else key}'.",
                        required=True,
                        key=key,
                        askable=True,
                        options=[option.label for option in field.options],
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
                        required=required,
                        key=key,
                        askable=False,
                        options=[option.label for option in field.options],
                    )
                )

        # Stage 2: try the model only for askable, non-refused fields.
        if self._model_client and unresolved:
            askable = [
                item
                for item in unresolved
                if item.askable and item.kind not in {"checkbox", "file", "password"}
            ]
            if askable:
                model_proposals = self._propose_with_model(askable, snapshot)
                if model_proposals:
                    proposed_ids = {item.field_id for item in model_proposals}
                    proposals.extend(model_proposals)
                    unresolved = [item for item in unresolved if item.field_id not in proposed_ids]

        required_fields = sum(1 for value in field_required.values() if value)
        filled_required = sum(
            1 for item in proposals if field_required.get(item.field_id, False)
        )
        filled_optional = sum(
            1 for item in proposals if not field_required.get(item.field_id, False)
        )

        return FillPlan(
            url=snapshot.url,
            title=snapshot.title,
            proposals=proposals,
            unresolved=unresolved,
            profile_schema=self.profile.schema,
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            total_fields=total_fields,
            required_fields=required_fields,
            optional_fields=total_fields - required_fields,
            filled_required=filled_required,
            filled_optional=filled_optional,
            skipped_optional=skipped_optional,
        )

    # -- model assistance --------------------------------------------------

    def _propose_with_model(
        self, unresolved: list[Unresolved], snapshot: PageSnapshot
    ) -> list[Proposal]:
        """Call the model for unresolved fields and validate proposals."""
        unresolved_fields = []
        for u in unresolved:
            field_meta = next((f for f in snapshot.fields if f.id == u.field_id), None)
            if field_meta:
                unresolved_fields.append(
                    {
                        "field_id": u.field_id,
                        "label": u.label,
                        "kind": u.kind,
                        "options": [
                            {"value": o.value, "label": o.label} for o in field_meta.options
                        ],
                        "autocomplete": field_meta.autocomplete,
                        "sensitivity": self._sensitivity_for_field(field_meta),
                        "max_length": field_meta.max_length,
                        "pattern": field_meta.pattern,
                        "placeholder": field_meta.placeholder,
                    }
                )

        if not unresolved_fields:
            return []

        try:
            response = self._model_client.propose(unresolved_fields, self.profile)
        except ModelError as e:
            logging.getLogger(__name__).warning("Model proposal failed: %s", e)
            return []

        return self._validate_model_proposals(response.proposals, unresolved_fields, response)

    def _validate_model_proposals(
        self,
        model_proposals: tuple,
        unresolved_fields: list[dict],
        response,
    ) -> list[Proposal]:
        """Validate model proposals against field metadata and safety rules."""
        validated: list[Proposal] = []
        field_by_id = {u["field_id"]: u for u in unresolved_fields}

        for mp in model_proposals:
            field_meta = field_by_id.get(mp.field_id)
            if not field_meta:
                continue
            proposal = self._validate_single_proposal(mp, field_meta)
            if proposal:
                proposal.source = f"model:{response.model_name}"
                proposal.confidence = round(min(proposal.confidence, mp.confidence), 2)
                validated.append(proposal)
        return validated

    def _validate_single_proposal(self, mp, field_meta: dict) -> Proposal | None:
        """Validate a single model proposal."""
        field_id = mp.field_id
        value = mp.value.strip() if mp.value else ""
        confidence = mp.confidence
        if confidence < 0.3:
            return None

        haystack = " ".join(part for part in (field_meta.get("label"),) if part).lower()
        kind = field_meta.get("kind", "text")
        if kind in {"file", "password"}:
            return None
        if HIGH_RISK.search(haystack):
            return None
        if kind == "checkbox":
            if self._is_payment_checkbox(haystack) or CONSENT.search(haystack):
                return None
        if kind in {"radio", "select"} and CONSENT.search(haystack):
            return None

        options = field_meta.get("options", [])
        if kind == "select":
            valid_values = [o["value"] for o in options if o["value"]]
            if value not in valid_values:
                return None
            action = "select_option"
            option_label = next((o["label"] for o in options if o["value"] == value), None)
        elif kind == "radio":
            valid_values = [o["value"] for o in options if o["value"]]
            if value not in valid_values:
                return None
            action = "choose_radio"
            option_label = next((o["label"] for o in options if o["value"] == value), None)
        elif kind == "date":
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                return None
            action = "set_value"
            option_label = None
        elif kind == "email":
            if not is_valid_email(value):
                return None
            action = "set_value"
            option_label = None
        elif kind == "checkbox":
            normalized = value.lower()
            if normalized in {"on", "true", "yes", "1"}:
                value = "on"
            elif normalized in {"off", "false", "no", "0"}:
                value = "off"
            else:
                return None
            action = "set_value"
            option_label = None
        else:
            action = "set_value"
            option_label = None

        max_length = field_meta.get("max_length")
        if max_length and len(value) > int(max_length):
            return None
        pattern = str(field_meta.get("pattern") or "")
        if pattern and action == "set_value":
            try:
                if not re.fullmatch(pattern, value):
                    return None
            except re.error:
                return None

        sensitivity = field_meta.get("sensitivity", "low")
        requires_confirmation = sensitivity == "high" or kind == "checkbox"

        return Proposal(
            field_id=field_id,
            label=field_meta.get("label", field_id),
            key="model:" + field_id,
            value=value,
            action=action,
            option_label=option_label,
            source=f"model:{field_id}",
            confidence=confidence,
            sensitivity=sensitivity,
            requires_confirmation=requires_confirmation,
            notes=mp.reasoning,
        )

    def _is_payment_checkbox(self, label: str) -> bool:
        """Check if a checkbox is payment-related."""
        payment_keywords = [
            "payment",
            "card",
            "billing",
            "charge",
            "subscription",
            "purchase",
            "buy",
            "pay",
            "credit",
            "debit",
            "iban",
            "invoice",
        ]
        return any(kw in label for kw in payment_keywords)

    def _sensitivity_for_field(self, field: FieldSnapshot) -> str:
        """Get sensitivity level for a field (for model context)."""
        label = (field.label or "").lower()
        if any(kw in label for kw in ["password", "ssn", "passport", "tax", "license", "card"]):
            return "high"
        if any(kw in label for kw in ["email", "phone", "address", "date", "birth"]):
            return "medium"
        return "low"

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

        custom = self._custom_key(field)
        if custom:
            return custom, 0.9, f"saved answer '{custom}'"

        if field.kind == "checkbox":
            preference = self._preference_key(field)
            if preference:
                return preference, 0.9, f"preference '{preference}'"

        return None, 0.0, ""

    def _custom_key(self, field: FieldSnapshot) -> str | None:
        candidates = []
        for value in (field.label, field.name, field.element_id, field.placeholder):
            if value:
                candidates.append(_slug(value))
        for slug in candidates:
            key = f"custom.{slug}"
            if self.profile.has(key):
                return key
        return None

    def _preference_key(self, field: FieldSnapshot) -> str | None:
        haystack = normalize(
            " ".join(part for part in (field.label, field.name, field.placeholder) if part)
        )
        if not haystack:
            return None
        words = set(haystack.split())
        for key, fact in self.profile.facts.items():
            if not key.startswith("preferences.") or fact.is_empty:
                continue
            leaf = normalize(key.split(".", 1)[1])
            if not leaf:
                continue
            leaf_words = set(leaf.split())
            if leaf in haystack or (leaf_words and leaf_words <= words):
                return key
        return None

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

        if field.kind == "checkbox":
            truth = fact.as_bool() if fact is not None else None
            if truth is None:
                normalized = raw_value.strip().casefold()
                if normalized in {"yes", "true", "1", "y", "on"}:
                    truth = True
                elif normalized in {"no", "false", "0", "n", "off"}:
                    truth = False
            if truth is None:
                return None, f"Your preference '{key}' is not a yes/no value."
            return (
                self._proposal(
                    field,
                    key,
                    "on" if truth else "off",
                    "set_value",
                    "checked" if truth else "unchecked",
                    match_confidence,
                    1.0,
                    sensitivity,
                    True,
                    f"{note}; profile preference".strip("; "),
                ),
                None,
            )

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
        date_label = ""
        if key == "identity.date_of_birth" or (field_def and field_def.type == "date") or field.kind == "date":
            date_info = format_date_info(
                raw_value,
                field.kind,
                self.profile.locale,
                placeholder=field.placeholder,
                pattern=field.pattern,
            )
            if date_info is None:
                return None, "The date in your profile could not be read."
            value = date_info.value
            date_label = (
                f"date format {date_info.format_label} from {date_info.source}"
            )
            if date_info.inferred:
                requires_confirmation = True
        elif key == "address.country" or (field_def and field_def.type == "country"):
            value = format_country(raw_value, field.label)
        elif field_def and field_def.choice_map:
            value = aliases[0] if aliases else raw_value
        elif (field_def and field_def.type == "email") or field.kind == "email":
            if not is_valid_email(raw_value):
                return None, "The email in your profile does not look valid."

        if field.max_length and len(value) > field.max_length:
            return None, f"The value is longer than this field allows ({field.max_length} characters)."

        if date_label:
            note = f"{note}; {date_label}" if note else date_label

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
            if self._is_payment_checkbox(haystack.casefold()):
                return "Blocked for safety. micro pen never fills payment checkboxes."
            if CONSENT.search(haystack):
                return "Consent must be given by you, not by the agent."
            return None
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
