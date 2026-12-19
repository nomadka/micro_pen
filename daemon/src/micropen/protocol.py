"""Wire protocol shared by the daemon and the browser extension.

Keep this file boring and versioned. The extension has a matching TypeScript
definition in ``extension/lib/protocol.ts``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

PROTOCOL_VERSION = 2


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
    content: str = ""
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
    required: bool = False  # True if field is required (HTML required attr or critical)
    key: str | None = None  # Profile key to write when the user answers in chat
    askable: bool = False  # True when chat can collect a missing profile value
    options: list[str] = Field(default_factory=list)


class FillPlan(BaseModel):
    url: str = ""
    title: str = ""
    proposals: list[Proposal] = Field(default_factory=list)
    unresolved: list[Unresolved] = Field(default_factory=list)
    profile_schema: str = ""
    generated_at: str = ""
    session_id: int | None = None
    # Completion stats for UI progress bar
    total_fields: int = 0
    required_fields: int = 0
    optional_fields: int = 0
    filled_required: int = 0
    filled_optional: int = 0
    skipped_optional: int = 0


class VerifyResult(BaseModel):
    field_id: str
    ok: bool
    value: str = ""
    error: str | None = None


# --- New Stage 2 message types ---


class ModelInfo(BaseModel):
    """Runtime and model information."""
    kind: str  # "ollama", "lm_studio", "llama_cpp", "cloud", "none"
    name: str  # Display name
    base_url: str
    version: str | None = None
    models: list[str] = Field(default_factory=list)
    device: str | None = None  # "cuda", "cpu", "metal", "cloud"
    vram_free_mb: int | None = None
    ram_free_mb: int | None = None
    requires_warning: bool = False


class ModelProposal(BaseModel):
    """A single model proposal for an unresolved field."""
    field_id: str
    value: str
    confidence: float
    reasoning: str | None = None


class ModelProposeRequest(BaseModel):
    """Request model proposals for unresolved fields."""
    snapshot: PageSnapshot
    unresolved: list[Unresolved]
    model_name: str | None = None
    force_cpu: bool = False


class ModelProposeResponse(BaseModel):
    """Response with model proposals."""
    proposals: list[ModelProposal]
    model_name: str
    runtime_device: str
    raw_response: str = ""


class ChatMessage(BaseModel):
    """Free-form chat message."""
    text: str
    profile_summary: dict[str, Any] | None = None
    page_context: str = ""


class ChatResponse(BaseModel):
    reply: str


class DocumentFolder(BaseModel):
    path: str
    label: str
    granted: bool = False


class DocumentGrantRequest(BaseModel):
    path: str
    grant: bool  # True = allow, False = deny


class DocumentFile(BaseModel):
    path: str
    name: str
    size_bytes: int
    mime_type: str | None = None
    modified_at: str = ""


class DocumentListRequest(BaseModel):
    path: str
    recursive: bool = True
    extensions: list[str] | None = None  # e.g., [".pdf", ".txt", ".md"]


class DocumentListResponse(BaseModel):
    folders: list[dict[str, Any]]  # path, label, granted


class DocumentReadRequest(BaseModel):
    path: str


class DocumentReadResponse(BaseModel):
    path: str
    name: str
    size_bytes: int
    mime_type: str
    content: str
    truncated: bool = False


class AttachmentsListRequest(BaseModel):
    extensions: list[str] | None = None  # e.g., [".pdf", ".png", ".jpg"]


class AttachmentsListResponse(BaseModel):
    files: list[DocumentFile]


class FileUploadProposal(BaseModel):
    """Proposal for a file upload field."""
    field_id: str
    label: str
    proposed_file: DocumentFile | None = None
    alternatives: list[DocumentFile] = Field(default_factory=list)
    requires_confirmation: bool = True


class RuntimeListResponse(BaseModel):
    runtimes: list[ModelInfo]
    current: ModelInfo | None = None


class ModelListResponse(BaseModel):
    models: list[dict[str, Any]]  # ManagedModelInfo
    default: str | None = None
    total_size_bytes: int = 0


class ModelDownloadRequest(BaseModel):
    key: str  # Key from known models catalog


class ModelDownloadProgress(BaseModel):
    key: str
    downloaded: int
    total: int
    status: str  # "downloading", "completed", "failed"


class ModelDownloadResponse(BaseModel):
    success: bool
    model: dict[str, Any] | None = None
    error: str | None = None


class DoctorResponse(BaseModel):
    """Extended doctor output for CLI and panel."""
    daemon: dict[str, Any] = Field(default_factory=dict)
    profile: dict[str, Any] = Field(default_factory=dict)
    model: dict[str, Any] = Field(default_factory=dict)
    runtime: dict[str, Any] = Field(default_factory=dict)
    audit: dict[str, Any] = Field(default_factory=dict)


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
