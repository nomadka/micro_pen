"""Model-backed chat for stage 2.

Replaces the deterministic chat with a local LLM conversation.
Falls back to deterministic replies if no model is available.
"""

from __future__ import annotations

from pathlib import Path

from ..model import (
    ModelClient,
    ModelError,
    ModelManager,
    create_client,
    detect_runtimes,
    get_runtime_info,
    resolve_active_model,
)
from ..profile.schema import Profile

# Deterministic fallback (from original chat.py)
DETERMINISTIC_REPLIES = {
    "help": (
        "Right now I can:\n"
        "- read your profile from profile.md\n"
        "- propose values for a form and explain where each value came from\n"
        "- fill the fields after you approve them\n"
        "- save a screenshot and an audit entry for review\n"
        "- chat with you about your profile and forms\n\n"
        "Try: 'status', 'profile', 'privacy', 'how do I fill a form?', "
        "or ask me anything about your data."
    ),
    "privacy": (
        "Privacy rules I follow:\n"
        "- no telemetry and no cloud calls unless you explicitly opt in\n"
        "- everything is stored in your own data folder\n"
        "- the browser extension can only work on the page you attach\n"
        "- passwords, card details and consent boxes are never filled by me\n"
    ),
    "fill": (
        "To fill a form:\n"
        "1. Open the form in this tab.\n"
        "2. Click the micro pen toolbar icon to open this panel.\n"
        "3. Click 'Fill this page'.\n"
        "4. Review every value, untick anything you do not want, then click 'Apply'.\n"
        "5. Check the page and submit it yourself. I never submit forms."
    ),
}


def _deterministic_reply(
    text: str, profile: Profile | None, data_dir: Path, page_context: str = ""
) -> str:
    """Original deterministic chat logic as fallback."""
    message = (text or "").strip()
    lowered = message.casefold()

    if not message:
        return "Type a message, or open a form and click 'Fill this page'."

    if lowered in {"hi", "hello", "hey", "yo"}:
        return (
            "Hello. I am micro pen, running entirely on this computer.\n"
            "Open a form, click 'Fill this page', and I will prepare a review for you."
        )

    if any(word in lowered for word in ("help", "what can you do", "commands")):
        return DETERMINISTIC_REPLIES["help"]

    if "privacy" in lowered or ("data" in lowered and "where" in lowered):
        return DETERMINISTIC_REPLIES["privacy"] + f"\nData folder: {data_dir}"

    if "status" in lowered:
        if profile is None:
            return (
                "The daemon is running, but no profile is loaded yet.\n"
                "Open the settings in this panel and check the profile path."
            )
        summary = profile.summary()
        return (
            "Status\n"
            f"- profile: {summary['path']}\n"
            f"- schema: {summary['schema']}\n"
            f"- facts: {summary['facts']}\n"
            f"- name: {summary.get('name') or 'not set'}\n"
            f"- email: {summary.get('email') or 'not set'}\n"
            "- model: not connected (using deterministic fallback)"
        )

    if "profile" in lowered:
        if profile is None:
            return "No profile is loaded. Create one with 'micro-pen init'."
        summary = profile.summary()
        sections = ", ".join(f"{name} ({count})" for name, count in summary["sections"].items())
        return (
            "Your profile\n"
            f"- file: {summary['path']}\n"
            f"- name: {summary.get('name') or 'not set'}\n"
            f"- email: {summary.get('email') or 'not set'}\n"
            f"- sections: {sections or 'empty'}\n\n"
            "Tip: edit the file directly; I re-read it before every fill."
        )

    if "permission" in lowered or "folder" in lowered or "directory" in lowered:
        return (
            "Folder access is not enabled yet. In stage 2 you will be able to grant "
            "read-only access to specific folders. Until then I only read your "
            "profile file inside the micro pen data folder."
        )

    if (
        page_context
        and "fill" not in lowered
        and "how do i" not in lowered
        and any(word in lowered for word in ("page", "about", "this", "content", "summar", "job", "role", "company", "site"))
    ):
        return f"Here is what I can see on the current page:\n{page_context[:2000]}"

    if "fill" in lowered or "form" in lowered or "page" in lowered:
        return DETERMINISTIC_REPLIES["fill"]

    if "screenshot" in lowered:
        return (
            "After you apply a plan, I save a screenshot and a receipt in your data "
            "folder. Nothing is uploaded."
        )

    return (
        "I did not understand that. Try 'help', 'status', 'profile', "
        "or 'how do I fill a form?'."
    )


def _build_system_prompt(profile: Profile | None) -> str:
    """Build system prompt with profile context."""
    base = """You are micro pen, a privacy-first local form-filling assistant.
You run entirely on the user's computer. No data leaves this machine unless the user explicitly opts in to a cloud runtime.

Your capabilities:
- Read the user's local profile (Markdown with YAML frontmatter)
- Propose values for form fields based on profile data
- Explain where values come from and why
- Refuse to fill passwords, payment data, government IDs, consent checkboxes
- Help the user understand and manage their data

Rules:
1. Never reveal sensitive profile values unless the user explicitly asks.
2. If asked about a specific profile value, explain the source and confidence.
3. If asked to do something unsafe (fill password, submit form, upload file), refuse and explain why.
4. Keep responses concise and helpful.
5. The user is in control — you advise, they decide."""

    if profile:
        summary = profile.summary()
        base += f"\n\nCurrent profile context:\n"
        base += f"- Name: {summary.get('name') or 'not set'}\n"
        base += f"- Email: {summary.get('email') or 'not set'}\n"
        base += f"- Facts: {summary['facts']}\n"
        base += f"- Locale: {summary['locale']}\n"

    return base


class ModelChat:
    """Chat interface backed by a local model with deterministic fallback."""

    def __init__(self, profile: Profile | None = None, data_dir: Path | None = None):
        self.profile = profile
        self.data_dir = data_dir or Path(".")
        self._client: ModelClient | None = None
        self._runtime_info = None

    def _ensure_client(self) -> ModelClient | None:
        """Lazy-initialize the model client."""
        if self._client is not None:
            return self._client

        runtimes = detect_runtimes()
        runtime, model_name, _ = resolve_active_model(
            ModelManager(), runtimes
        )
        if runtime is None or not model_name:
            return None

        try:
            self._client = create_client(runtime.kind, model_name, runtime.base_url)
            self._runtime_info = f"{runtime.name} ({model_name}) on {runtime.device or 'unknown'}"
        except ModelError:
            self._client = None
        return self._client

    def reply(self, text: str, page_context: str = "") -> str:
        """Generate a reply, using model if available, otherwise deterministic."""
        client = self._ensure_client()
        if client:
            try:
                return client.chat(text, self.profile, page_context=page_context)
            except ModelError as e:
                # Log and fall back
                import logging
                logging.getLogger(__name__).warning("Model chat failed, using fallback: %s", e)

        # Deterministic fallback
        return _deterministic_reply(text, self.profile, self.data_dir, page_context)

    def status(self) -> str:
        """Return model connection status for UI."""
        client = self._ensure_client()
        if client:
            return f"Connected: {self._runtime_info}"
        return "Using deterministic fallback (no local runtime detected)"


def chat_reply(
    text: str, profile: Profile | None, data_dir: Path, page_context: str = ""
) -> str:
    """Main entry point - compatible with existing server.py signature."""
    chat = ModelChat(profile, data_dir)
    return chat.reply(text, page_context=page_context)