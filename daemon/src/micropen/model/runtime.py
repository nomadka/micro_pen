"""Runtime detection and metadata for local and cloud LLM runtimes."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from urllib.parse import urlparse

from micropen.paths import data_dir


class RuntimeKind(str, Enum):
    """Supported runtime kinds."""

    OLLAMA = "ollama"
    LM_STUDIO = "lm_studio"
    LLAMA_CPP = "llama_cpp"
    CLOUD = "cloud"
    NONE = "none"


@dataclass(frozen=True)
class RuntimeInfo:
    """Information about a detected runtime."""

    kind: RuntimeKind
    base_url: str
    name: str
    version: str | None = None
    models: tuple[str, ...] = ()
    device: str | None = None  # "cuda", "cpu", "metal", etc.
    vram_free_mb: int | None = None
    ram_free_mb: int | None = None
    requires_warning: bool = False  # True for cloud runtimes

    def display_name(self) -> str:
        parts = [self.name]
        if self.version:
            parts.append(f"v{self.version}")
        if self.device:
            parts.append(f"({self.device})")
        if self.requires_warning:
            parts.append("[CLOUD]")
        return " ".join(parts)


# Default local runtime endpoints
DEFAULT_ENDPOINTS: dict[RuntimeKind, str] = {
    RuntimeKind.OLLAMA: "http://127.0.0.1:11434",
    RuntimeKind.LM_STUDIO: "http://127.0.0.1:1234",
    RuntimeKind.LLAMA_CPP: "http://127.0.0.1:8080",
}

# Models directory under micro pen data
MODELS_DIR = data_dir() / "models"


def _http_get_json(url: str, timeout: float = 3.0) -> dict[str, Any] | None:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            import json
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, urllib.error.HTTPError, socket.timeout, ValueError):
        return None


def _detect_ollama_device(base_url: str) -> str:
    """Report whether Ollama is using VRAM or CPU.

    /api/ps shows the currently loaded models with a size_vram field. When no
    model is loaded yet, fall back to checking whether an NVIDIA GPU is present.
    """
    ps = _http_get_json(f"{base_url}/api/ps")
    if ps is not None:
        loaded = ps.get("models") or []
        if loaded:
            return "vram" if any(int(m.get("size_vram") or 0) > 0 for m in loaded) else "cpu"
    nvidia = shutil.which("nvidia-smi")
    if nvidia:
        try:
            result = subprocess.run([nvidia, "-L"], capture_output=True, text=True, timeout=2)
            if result.returncode == 0 and result.stdout.strip():
                return "vram"
        except Exception:
            pass
    return "cpu"


def _check_ollama(base_url: str) -> RuntimeInfo | None:
    data = _http_get_json(f"{base_url}/api/tags")
    if not data:
        return None
    models = tuple(m.get("name", "") for m in data.get("models", []) if m.get("name"))
    # Try to get version
    ver_data = _http_get_json(f"{base_url}/api/version")
    version = ver_data.get("version") if ver_data else None
    return RuntimeInfo(
        kind=RuntimeKind.OLLAMA,
        base_url=base_url,
        name="Ollama",
        version=version,
        models=models,
        device=_detect_ollama_device(base_url),
        requires_warning=False,
    )


def _check_lm_studio(base_url: str) -> RuntimeInfo | None:
    # LM Studio uses OpenAI-compatible /v1/models
    data = _http_get_json(f"{base_url}/v1/models")
    if not data:
        return None
    models = tuple(m.get("id", "") for m in data.get("data", []) if m.get("id"))
    return RuntimeInfo(
        kind=RuntimeKind.LM_STUDIO,
        base_url=base_url,
        name="LM Studio",
        version=None,
        models=models,
        device="cuda",
        requires_warning=False,
    )


def _check_llama_cpp(base_url: str) -> RuntimeInfo | None:
    # llama.cpp server uses OpenAI-compatible /v1/models
    data = _http_get_json(f"{base_url}/v1/models")
    if not data:
        return None
    models = tuple(m.get("id", "") for m in data.get("data", []) if m.get("id"))
    # Try to get server info
    info_data = _http_get_json(f"{base_url}/v1/server/info")
    version = None
    device = "cpu"
    if info_data:
        version = info_data.get("version")
        # llama.cpp often reports "cuda" or "metal" in build info
        build = info_data.get("build_info", "")
        if "cuda" in build.lower():
            device = "cuda"
        elif "metal" in build.lower():
            device = "metal"
    return RuntimeInfo(
        kind=RuntimeKind.LLAMA_CPP,
        base_url=base_url,
        name="llama.cpp server",
        version=version,
        models=models,
        device=device,
        requires_warning=False,
    )


def _check_cloud(base_url: str) -> RuntimeInfo | None:
    # Generic OpenAI-compatible cloud endpoint
    # We just verify it responds; actual model list may require auth
    data = _http_get_json(f"{base_url}/v1/models")
    if data is None:
        # Some cloud endpoints require auth for /v1/models; try a cheaper check
        try:
            req = urllib.request.Request(f"{base_url}/v1/models", method="HEAD")
            with urllib.request.urlopen(req, timeout=3.0):
                return RuntimeInfo(
                    kind=RuntimeKind.CLOUD,
                    base_url=base_url,
                    name="Cloud runtime (OpenAI-compatible)",
                    version=None,
                    models=(),
                    device="cloud",
                    requires_warning=True,
                )
        except Exception:
            return None
    models = tuple(m.get("id", "") for m in data.get("data", []) if m.get("id"))
    return RuntimeInfo(
        kind=RuntimeKind.CLOUD,
        base_url=base_url,
        name="Cloud runtime (OpenAI-compatible)",
        version=None,
        models=models,
        device="cloud",
        requires_warning=True,
    )


DETECTORS: dict[RuntimeKind, callable] = {
    RuntimeKind.OLLAMA: _check_ollama,
    RuntimeKind.LM_STUDIO: _check_lm_studio,
    RuntimeKind.LLAMA_CPP: _check_llama_cpp,
    RuntimeKind.CLOUD: _check_cloud,
}


def detect_runtimes(
    include_cloud: bool = False, cloud_url: str | None = None
) -> list[RuntimeInfo]:
    """Detect available local runtimes. Optionally include a cloud endpoint.

    Args:
        include_cloud: Whether to check the cloud endpoint.
        cloud_url: Base URL for cloud runtime (e.g., "https://api.openai.com").
                   If not provided, reads MICRO_PEN_CLOUD_URL env var.

    Returns:
        List of RuntimeInfo for each detected runtime, sorted by preference
        (local first, then cloud).
    """
    runtimes: list[RuntimeInfo] = []

    # Check local runtimes in preference order
    for kind in (RuntimeKind.OLLAMA, RuntimeKind.LM_STUDIO, RuntimeKind.LLAMA_CPP):
        base_url = os.environ.get(f"MICRO_PEN_{kind.value.upper()}_URL") or DEFAULT_ENDPOINTS[kind]
        info = DETECTORS[kind](base_url)
        if info:
            runtimes.append(info)

    # Check cloud if requested
    if include_cloud:
        url = cloud_url or os.environ.get("MICRO_PEN_CLOUD_URL")
        if url:
            info = _check_cloud(url.rstrip("/"))
            if info:
                runtimes.append(info)

    return runtimes


def get_runtime_info(runtime_kind: RuntimeKind, base_url: str | None = None) -> RuntimeInfo | None:
    """Get detailed info for a specific runtime kind."""
    url = base_url or DEFAULT_ENDPOINTS.get(runtime_kind)
    if not url:
        return None
    detector = DETECTORS.get(runtime_kind)
    if not detector:
        return None
    return detector(url)


def models_dir() -> str:
    """Return the path where micro pen stores downloaded models."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    return str(MODELS_DIR)