"""Model management: download, list, switch, delete models within micro pen.

Models are stored under the micro pen data directory (models/).
No external provider UIs required.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from micropen.model.runtime import MODELS_DIR, RuntimeInfo, RuntimeKind, get_runtime_info
from micropen.paths import data_dir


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
        self.models_dir = Path(models_dir or MODELS_DIR)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.models_dir / "registry.json"
        self._registry: dict[str, ModelInfo] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        if self.registry_path.exists():
            try:
                data = json.loads(self.registry_path.read_text())
                for k, v in data.items():
                    self._registry[k] = ModelInfo(**v)
            except Exception:
                self._registry = {}

    def _save_registry(self) -> None:
        data = {k: v.__dict__ for k, v in self._registry.items()}
        self.registry_path.write_text(json.dumps(data, indent=2))

    def list_models(self) -> list[ModelInfo]:
        """List all managed models."""
        return list(self._registry.values())

    def get_model(self, name: str) -> ModelInfo | None:
        """Get model info by name (key or filename)."""
        if name in self._registry:
            return self._registry[name]
        # Try by filename
        for m in self._registry.values():
            if m.filename == name:
                return m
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
                from .runtime import detect_runtimes
                runtimes = detect_runtimes()
                for runtime in runtimes:
                    if runtime.kind == model.runtime_kind:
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

            # Create model name for Ollama (sanitize)
            ollama_name = f"micro-pen-{model.name.lower().replace(' ', '-').replace('(', '').replace(')', '').replace('_', '-')}"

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

        # Check if model already exists in runtime (by ollama_name or derived name)
        ollama_name = model.ollama_name
        if ollama_name and f"{ollama_name}:latest" in runtime.models:
            return True

        # Also check by derived name pattern
        derived_name = f"micro-pen-{model.name.lower().replace(' ', '-').replace('(', '').replace(')', '').replace('_', '-')}"
        if f"{derived_name}:latest" in runtime.models:
            # Update the stored ollama_name
            model.ollama_name = derived_name
            self._save_registry()
            return True

        # Try to install
        return self.install_model_for_runtime(runtime, model_name)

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


def create_manager() -> ModelManager:
    """Factory for the default model manager."""
    return ModelManager()