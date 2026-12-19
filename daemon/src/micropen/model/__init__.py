"""Model runtime adapter package.

Provides a unified interface for local and opt-in cloud LLM runtimes:
- Ollama (/api)
- LM Studio (/v1 OpenAI-compatible)
- llama.cpp server (/v1 OpenAI-compatible)
- Opt-in cloud runtimes (OpenAI-compatible) with explicit warnings

The model has no tools, no page access, and cannot execute actions.
It only returns structured proposals that Python validates.
"""

from .client import ModelClient, ModelError, ModelProposal, create_client
from .manager import (
    ModelManager,
    ModelInfo,
    current_model_info,
    resolve_active_model,
    select_model,
)
from .runtime import RuntimeKind, detect_runtimes, get_runtime_info

__all__ = [
    "ModelClient",
    "ModelError",
    "ModelProposal",
    "create_client",
    "ModelManager",
    "ModelInfo",
    "current_model_info",
    "resolve_active_model",
    "select_model",
    "RuntimeKind",
    "detect_runtimes",
    "get_runtime_info",
]