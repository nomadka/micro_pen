"""Deterministic chat replies for stage 1.

The local model lands in stage 2. Until then the side panel still has a useful
chat: it can explain status, the profile, privacy rules and how to fill a page.
"""

from __future__ import annotations

from pathlib import Path

from .profile.schema import Profile


def chat_reply(text: str, profile: Profile | None, data_dir: Path) -> str:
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
        return (
            "Right now I can:\n"
            "- read your profile from profile.md\n"
            "- propose values for a form and explain where each value came from\n"
            "- fill the fields after you approve them\n"
            "- save a screenshot and an audit entry for review\n\n"
            "Try: 'status', 'profile', 'privacy', or 'how do I fill a form?'.\n"
            "The local language model arrives in the next stage."
        )

    if "privacy" in lowered or "data" in lowered and "where" in lowered:
        return (
            "Privacy rules I follow:\n"
            "- no telemetry and no cloud calls\n"
            "- everything is stored in your own data folder\n"
            "- the browser extension can only work on the page you attach\n"
            "- passwords, card details and consent boxes are never filled by me\n\n"
            f"Data folder: {data_dir}"
        )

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
            "- model: not connected yet (stage 2)"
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

    if "fill" in lowered or "form" in lowered or "page" in lowered:
        return (
            "To fill a form:\n"
            "1. Open the form in this tab.\n"
            "2. Click the micro pen toolbar icon to open this panel.\n"
            "3. Click 'Fill this page'.\n"
            "4. Review every value, untick anything you do not want, then click 'Apply'.\n"
            "5. Check the page and submit it yourself. I never submit forms."
        )

    if "screenshot" in lowered:
        return (
            "After you apply a plan, I save a screenshot and a receipt in your data "
            "folder. Nothing is uploaded."
        )

    return (
        "I did not understand that yet. I am the stage-1 assistant, so I only know "
        "a few commands. The local model will handle free conversation in stage 2.\n"
        "Try 'help', 'status', 'profile', or 'how do I fill a form?'."
    )
