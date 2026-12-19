"""Model management: download, list, switch, delete models within micro pen.

Models are stored under the micro pen data directory (models/).
No external provider UIs required.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from micropen.model.runtime import (
    RuntimeInfo,
    RuntimeKind,
    detect_runtimes,
    get_runtime_info,
)
from micropen.paths import models_dir as default_models_dir


@dataclass
class ModelInfo:
    """Metadata for a managed model."""

    name: str  # Display name (e.g., "Qwen3-4B-Q4_K_M")
    filename: str  # Actual file name
    size_bytes: int
    runtime_kind: RuntimeKind  # Which runtime this model is for
    quantization: str  # e.g., "Q4_K_M", "Q8_0", "fp16"
    source_url: str  # Where it was downloaded from
    sha256: str | None = None
    licence: str | None = None
    description: str = ""
    is_default: bool = False
    ollama_name: str | None = None  # Name used in Ollama (e.g., "micro-pen-qwen3-4b")


# Known model configurations for easy downloading
# Note: File names must match Hugging Face repo exactly (case-sensitive)
KNOWN_MODELS: dict[str, dict[str, Any]] = {
    "qwen3-4b-q4_k_m": {
        "name": "Qwen3-4B (Q4_K_M)",
        "filename": "Qwen3-4B-Q4_K_M.gguf",
        "url": "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
        "size_approx_mb": 2500,
        "quantization": "Q4_K_M",
        "runtime_kind": RuntimeKind.OLLAMA,  # Works with Ollama, llama.cpp
        "licence": "Apache-2.0",
        "description": "Strong multilingual instruction model, 4B params, 4-bit quantized.",
    },
    "gemma-2-2b-q4_k_m": {
        "name": "Gemma 2 2B (Q4_K_M) - CPU fallback",
        "filename": "gemma-2-2b-it-q4_k_m.gguf",
        "url": "https://huggingface.co/google/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-q4_k_m.gguf",
        "size_approx_mb": 1500,
        "quantization": "Q4_K_M",
        "runtime_kind": RuntimeKind.OLLAMA,
        "licence": "Gemma licence (research-friendly)",
        "description": "Compact general-purpose model from Google.",
    },
    "granite-3.1-2b-q4_k_m": {
        "name": "Granite 3.1 2B (Q4_K_M) - CPU fallback",
        "filename": "granite-3.1-2b-instruct-q4_k_m.gguf",
        "url": "https://huggingface.co/ibm-granite/granite-3.1-2b-instruct-GGUF/resolve/main/granite-3.1-2b-instruct-q4_k_m.gguf",
        "size_approx_mb": 1300,
        "quantization": "Q4_K_M",
        "runtime_kind": RuntimeKind.OLLAMA,
        "licence": "Apache-2.0",
        "description": "Small enterprise-oriented model from IBM.",
    },
    # CPU fallbacks (smaller)
    "qwen3-1.7b-q8_0": {
        "name": "Qwen3-1.7B (Q8_0) - CPU fallback",
        "filename": "Qwen3-1.7B-Q8_0.gguf",
        "url": "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q8_0.gguf",
        "size_approx_mb": 1800,
        "quantization": "Q8_0",
        "runtime_kind": RuntimeKind.OLLAMA,
        "licence": "Apache-2.0",
        "description": "Smaller CPU-friendly model for machines without GPU.",
    },
    "smollm2-1.7b-q4_k_m": {
        "name": "SmolLM2-1.7B (Q4_K_M) - CPU fallback",
        "filename": "smollm2-1.7b-instruct-q4_k_m.gguf",
        "url": "https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct-GGUF/resolve/main/smollm2-1.7b-instruct-q4_k_m.gguf",
        "size_approx_mb": 1100,
        "quantization": "Q4_K_M",
        "runtime_kind": RuntimeKind.OLLAMA,
        "licence": "Apache-2.0",
        "description": "Tiny but capable CPU model from Hugging Face.",
    },
}


class ModelManager:
    """Manages model files within the micro pen data directory."""

    def __init__(self, models_dir: str | None = None):
        self.models_dir = Path(models_dir or default_models_dir())
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.models_dir / "registry.json"
        self.selection_path = self.models_dir / "selection.json"
        self._registry: dict[str, ModelInfo] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        if self.registry_path.exists():
            try:
                data = json.loads(self.registry_path.read_text())
                for k, v in data.items():
                    if isinstance(v.get("runtime_kind"), str):
                        try:
                            v["runtime_kind"] = RuntimeKind(v["runtime_kind"])
                        except ValueError:
                            pass
                    self._registry[k] = ModelInfo(**v)
            except Exception:
                self._registry = {}

    def _save_registry(self) -> None:
        data = {
            k: {**v.__dict__, "runtime_kind": _kind_value(v.runtime_kind)}
            for k, v in self._registry.items()
        }
        self.registry_path.write_text(json.dumps(data, indent=2))

    def _load_selection(self) -> str | None:
        try:
            data = json.loads(self.selection_path.read_text())
            value = data.get("runtime_model")
            return str(value) if value else None
        except Exception:
            return None

    def get_selected_runtime_model(self) -> str | None:
        """The runtime model id the user last selected, if any."""
        return self._load_selection()

    def set_selected_runtime_model(self, model_name: str | None) -> None:
        try:
            if model_name:
                self.selection_path.write_text(
                    json.dumps({"runtime_model": model_name}, indent=2)
                )
            elif self.selection_path.exists():
                self.selection_path.unlink()
        except OSError:
            pass

    def list_models(self) -> list[ModelInfo]:
        """List all managed models."""
        return list(self._registry.values())

    def get_model(self, name: str) -> ModelInfo | None:
        """Get model info by key, filename, display name, or runtime model id."""
        if name in self._registry:
            return self._registry[name]
        wanted = name.strip().lower()
        wanted_norm = _norm_model(name)
        for m in self._registry.values():
            if m.filename.lower() == wanted or m.name.lower() == wanted:
                return m
            if m.ollama_name and _norm_model(m.ollama_name) == wanted_norm:
                return m
        return None

    def _managed_matches(self, model: ModelInfo, runtime_model: str) -> bool:
        want = _norm_model(runtime_model)
        if want == _norm_model(derive_ollama_name(model.filename)):
            return True
        if model.ollama_name and want == _norm_model(model.ollama_name):
            return True
        # Existing Ollama installs may predate stored ollama_name. Match the
        # short model base (e.g. micro-pen-qwen3-4b) against the filename stem.
        base = want[len("micro-pen-"):] if want.startswith("micro-pen-") else want
        stem = _norm_model(Path(model.filename).stem)
        return len(base) >= 4 and (stem == base or stem.startswith(base + "-"))

    def match_managed(
        self, runtime_model: str, runtime_kind: RuntimeKind | str | None = None
    ) -> ModelInfo | None:
        kind = _kind_value(runtime_kind) if runtime_kind is not None else None
        for m in self._registry.values():
            if kind is not None and _kind_value(m.runtime_kind) != kind:
                continue
            if self._managed_matches(m, runtime_model):
                return m
        return None

    def find_in_runtime(self, model: ModelInfo, runtime_models: Any) -> str | None:
        for runtime_model in runtime_models:
            if self._managed_matches(model, runtime_model):
                return runtime_model
        return None

    def get_default_model(self) -> ModelInfo | None:
        """Get the currently marked default model."""
        for m in self._registry.values():
            if m.is_default:
                return m
        return None

    def set_default(self, name: str, ensure_in_runtime: bool = True) -> bool:
        """Mark a model as default and optionally ensure it's installed in the runtime."""
        model = self.get_model(name)
        if not model:
            return False
        for m in self._registry.values():
            m.is_default = False
        model.is_default = True
        self._save_registry()

        # Try to ensure the model is installed in the runtime
        if ensure_in_runtime:
            try:
                runtimes = detect_runtimes()
                for runtime in runtimes:
                    if _kind_value(runtime.kind) == _kind_value(model.runtime_kind):
                        self.ensure_model_in_runtime(runtime, model.name)
                        break
            except Exception:
                # Best effort - don't fail if runtime not available
                pass

        return True

    def remove_model(self, name: str) -> bool:
        """Remove a model file and registry entry."""
        model = self.get_model(name)
        if not model:
            return False
        file_path = self.models_dir / model.filename
        if file_path.exists():
            file_path.unlink()
        del self._registry[name]
        self._save_registry()
        return True

    def _verify_sha256(self, path: Path, expected: str | None) -> bool:
        if not expected:
            return True
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest() == expected.lower()

    def download_model(
        self,
        key: str,
        progress_callback: callable | None = None,
    ) -> ModelInfo:
        """Download a known model by key.

        Args:
            key: Key from KNOWN_MODELS (e.g., "qwen3-4b-q4_k_m")
            progress_callback: Optional callback(downloaded_bytes, total_bytes)

        Returns:
            ModelInfo for the downloaded model.
        """
        if key not in KNOWN_MODELS:
            raise ValueError(f"Unknown model key: {key}. Known: {list(KNOWN_MODELS.keys())}")

        spec = KNOWN_MODELS[key]
        url = spec["url"]
        filename = spec["filename"]
        dest = self.models_dir / filename

        if dest.exists():
            # Verify existing file
            existing = self.get_model(filename)
            if existing and self._verify_sha256(dest, existing.sha256):
                return existing
            # Re-download if verification fails
            dest.unlink()

        # Download with progress
        req = urllib.request.Request(url, headers={"User-Agent": "micro-pen/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                total = int(resp.headers.get("Content-Length", 0))
                downloaded = 0
                with dest.open("wb") as f:
                    while True:
                        chunk = resp.read(8192)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_callback:
                            progress_callback(downloaded, total)
        except Exception as e:
            if dest.exists():
                dest.unlink()
            raise RuntimeError(f"Download failed: {e}")

        # Verify and register
        sha256 = None
        if dest.exists():
            h = hashlib.sha256()
            with dest.open("rb") as f:
                for chunk in iter(lambda: f.read(8192), b""):
                    h.update(chunk)
            sha256 = h.hexdigest()

        model_info = ModelInfo(
            name=spec["name"],
            filename=filename,
            size_bytes=dest.stat().st_size,
            runtime_kind=spec["runtime_kind"],
            quantization=spec["quantization"],
            source_url=url,
            sha256=sha256,
            licence=spec.get("licence"),
            description=spec.get("description", ""),
            is_default=len(self._registry) == 0,  # First model becomes default
        )
        self._registry[key] = model_info
        self._save_registry()
        return model_info

    def install_model_for_runtime(self, runtime: RuntimeInfo, model_name: str) -> bool:
        """Install a model file into the runtime's model directory.

        For Ollama: creates model via `ollama create` with a Modelfile
        For llama.cpp: file just needs to be accessible
        For LM Studio: uses its model directory

        Returns True if installation was attempted (success not guaranteed).
        """
        model = self.get_model(model_name)
        if not model:
            return False

        src = self.models_dir / model.filename
        if not src.exists():
            return False

        if runtime.kind == RuntimeKind.OLLAMA:
            return self._install_ollama_model(model)
        elif runtime.kind == RuntimeKind.LLAMA_CPP:
            # llama.cpp server loads GGUF directly; ensure accessible
            return True
        elif runtime.kind == RuntimeKind.LM_STUDIO:
            # LM Studio has its own model dir
            return False

        return False

    def _install_ollama_model(self, model: ModelInfo) -> bool:
        """Create an Ollama model from the GGUF file using ollama create."""
        import subprocess
        import tempfile

        src = self.models_dir / model.filename
        if not src.exists():
            return False

        # Create a Modelfile
        modelfile_content = f"""FROM {src}
PARAMETER temperature 0.1
PARAMETER num_ctx 4096
"""

        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.modelfile', delete=False) as f:
                f.write(modelfile_content)
                modelfile_path = f.name

            # Stable micro pen name derived from the filename (e.g. micro-pen-qwen3-4b)
            ollama_name = derive_ollama_name(model.filename)

            result = subprocess.run(
                ["ollama", "create", ollama_name, "-f", modelfile_path],
                capture_output=True,
                text=True,
                timeout=120,
            )

            # Clean up temp file
            try:
                Path(modelfile_path).unlink()
            except Exception:
                pass

            if result.returncode == 0:
                # Store the Ollama model name in the model info for future reference
                model.ollama_name = ollama_name
                self._save_registry()
                return True
            else:
                print(f"Ollama create failed: {result.stderr}")
                return False

        except Exception as e:
            print(f"Failed to create Ollama model: {e}")
            return False

    def ensure_model_in_runtime(self, runtime: RuntimeInfo, model_name: str) -> bool:
        """Ensure a model is available in the runtime. Install if needed."""
        model = self.get_model(model_name)
        if not model:
            return False

        # Check if an equivalent model already exists in the runtime
        existing = self.find_in_runtime(model, runtime.models)
        if existing:
            model.ollama_name = existing
            self._save_registry()
            return True

        # Try to install
        return self.install_model_for_runtime(runtime, model.name)

    def get_model_path(self, name: str) -> Path | None:
        """Get the full path to a model file."""
        model = self.get_model(name)
        if not model:
            return None
        return self.models_dir / model.filename

    def total_size_bytes(self) -> int:
        return sum(m.size_bytes for m in self._registry.values())

    def known_models(self) -> dict[str, dict[str, Any]]:
        """Return the catalog of known downloadable models."""
        return KNOWN_MODELS.copy()


def _kind_value(kind: Any) -> str:
    return str(getattr(kind, "value", kind))


def _norm_model(name: str) -> str:
    base = str(name).strip().lower().split("/")[-1]
    if base.endswith(":latest"):
        base = base[: -len(":latest")]
    return base.replace("_", "-")


def derive_ollama_name(filename: str) -> str:
    """Derive a stable Ollama model name from a GGUF filename."""
    stem = Path(filename).stem.lower()
    parts = [
        part
        for part in stem.split("-")
        if part not in {"instruct", "it", "chat", "base", "gguf"}
        and not re.fullmatch(r"q\d+.*", part)
    ]
    return "micro-pen-" + ("-".join(parts) or stem)


def _short_label(name: str) -> str:
    return re.split(r"\s+[\(\-]", name, maxsplit=1)[0].strip() or name


def resolve_active_model(
    manager: ModelManager, runtimes: list[RuntimeInfo] | None = None
) -> tuple[RuntimeInfo | None, str | None, ModelInfo | None]:
    """Return (runtime, runtime_model_id, managed_model) for the active selection."""
    runtimes = detect_runtimes() if runtimes is None else runtimes
    if not runtimes:
        return None, None, None

    selected = manager.get_selected_runtime_model()
    if selected:
        selected_norm = _norm_model(selected)
        for runtime in runtimes:
            for mid in runtime.models:
                if _norm_model(mid) == selected_norm:
                    return runtime, mid, manager.match_managed(mid, runtime.kind)

    default = manager.get_default_model()
    if default:
        for runtime in runtimes:
            if _kind_value(runtime.kind) != _kind_value(default.runtime_kind):
                continue
            for mid in runtime.models:
                if manager._managed_matches(default, mid):
                    return runtime, mid, default

    for runtime in runtimes:
        if runtime.models:
            mid = runtime.models[0]
            return runtime, mid, manager.match_managed(mid, runtime.kind)
    return runtimes[0], None, None


def current_model_info(
    manager: ModelManager, runtimes: list[RuntimeInfo] | None = None
) -> dict[str, Any]:
    """Describe the active model and every switchable model for the UI."""
    runtimes = detect_runtimes() if runtimes is None else runtimes
    runtime, model_id, managed = resolve_active_model(manager, runtimes)

    models: list[dict[str, Any]] = []
    for r in runtimes:
        for mid in r.models:
            m = manager.match_managed(mid, r.kind)
            label = m.name if m else mid
            models.append(
                {
                    "id": mid,
                    "label": label,
                    "short_label": _short_label(label),
                    "runtime_kind": _kind_value(r.kind),
                    "runtime_name": r.name,
                    "device": r.device,
                    "size_bytes": m.size_bytes if m else None,
                    "managed": m is not None,
                    "installed": True,
                    "active": runtime is not None and r is runtime and mid == model_id,
                }
            )
    for m in manager.list_models():
        if any(manager._managed_matches(m, e["id"]) for e in models if e.get("installed")):
            continue
        label = m.name
        models.append(
            {
                "id": m.filename,
                "label": label,
                "short_label": _short_label(label),
                "runtime_kind": _kind_value(m.runtime_kind),
                "runtime_name": None,
                "device": None,
                "size_bytes": m.size_bytes,
                "managed": True,
                "installed": False,
                "active": False,
            }
        )

    active = None
    if runtime is not None and model_id is not None:
        label = managed.name if managed else model_id
        active = {
            "id": model_id,
            "label": label,
            "short_label": _short_label(label),
            "runtime_kind": _kind_value(runtime.kind),
            "runtime_name": runtime.name,
            "device": runtime.device,
            "managed": managed is not None,
        }
    return {"active": active, "models": models}


def select_model(
    manager: ModelManager, name: str, runtimes: list[RuntimeInfo] | None = None
) -> tuple[RuntimeInfo | None, str | None, bool]:
    """Select a managed or runtime model by id/name and persist the choice."""
    runtimes = detect_runtimes() if runtimes is None else runtimes
    managed = manager.get_model(name)

    if managed is None:
        wanted = _norm_model(name)
        for runtime in runtimes:
            for mid in runtime.models:
                if _norm_model(mid) == wanted:
                    manager.set_selected_runtime_model(mid)
                    matched = manager.match_managed(mid, runtime.kind)
                    if matched:
                        manager.set_default(matched.name, ensure_in_runtime=False)
                    return runtime, mid, True
        return None, None, False

    manager.set_default(managed.name, ensure_in_runtime=False)
    runtime_match: RuntimeInfo | None = None
    runtime_model: str | None = None
    for runtime in runtimes:
        if _kind_value(runtime.kind) != _kind_value(managed.runtime_kind):
            continue
        found = manager.find_in_runtime(managed, runtime.models)
        if found:
            runtime_match, runtime_model = runtime, found
            break
    if runtime_model is None:
        for runtime in runtimes:
            if _kind_value(runtime.kind) != _kind_value(managed.runtime_kind):
                continue
            if manager.ensure_model_in_runtime(runtime, managed.name):
                fresh = detect_runtimes()
                for fr in fresh:
                    if _kind_value(fr.kind) != _kind_value(managed.runtime_kind):
                        continue
                    found = manager.find_in_runtime(managed, fr.models)
                    if found:
                        runtime_match, runtime_model = fr, found
                        break
            break
    if runtime_model:
        manager.set_selected_runtime_model(runtime_model)
        return runtime_match, runtime_model, True
    return None, None, False


def create_manager() -> ModelManager:
    """Factory for the default model manager."""
    return ModelManager()