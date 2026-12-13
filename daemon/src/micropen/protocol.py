"""Wire protocol shared by the daemon and the browser extension.

Keep this file boring and versioned. The extension has a matching TypeScript
definition in ``extension/lib/protocol.ts``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

PROTOCOL_VERSION = 1


class Option(BaseModel):
    value: str = ""
    label: str = ""


class FieldSnapshot(BaseModel):
    id: str
    kind: str = "text"
    label: str = ""
    name: str = ""
    element_id: str = ""
    placeholder: str = ""
    autocomplete: str = ""
    required: bool = False
    disabled: bool = False
    read_only: bool = False
    options: list[Option] = Field(default_factory=list)
    current_value: str = ""
    max_length: int | None = None
    pattern: str = ""
    section: str = ""


class PageSnapshot(BaseModel):
    url: str = ""
    title: str = ""
    fields: list[FieldSnapshot] = Field(default_factory=list)


class Proposal(BaseModel):
    field_id: str
    label: str
    key: str
    value: str
    action: Literal["set_value", "select_option", "choose_radio"]
    option_label: str | None = None
    source: str
    confidence: float = 1.0
    sensitivity: str = "low"
    requires_confirmation: bool = False
    notes: str | None = None


class Unresolved(BaseModel):
    field_id: str
    label: str
    kind: str = "text"
    reason: str


class FillPlan(BaseModel):
    url: str = ""
    title: str = ""
    proposals: list[Proposal] = Field(default_factory=list)
    unresolved: list[Unresolved] = Field(default_factory=list)
    profile_schema: str = ""
    generated_at: str = ""
    session_id: int | None = None


class VerifyResult(BaseModel):
    field_id: str
    ok: bool
    value: str = ""
    error: str | None = None


class WSMessage(BaseModel):
    type: str
    id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


def envelope(message_type: str, request_id: str | None = None, **payload: Any) -> dict[str, Any]:
    data: dict[str, Any] = {"type": message_type, "v": PROTOCOL_VERSION}
    if request_id is not None:
        data["id"] = request_id
    data.update(payload)
    return data
