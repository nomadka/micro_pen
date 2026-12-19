"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import sys
import urllib.request
from pathlib import Path

from . import __version__
from .bootstrap import ensure_profile
from .model import (
    ModelManager,
    RuntimeKind,
    detect_runtimes,
    get_runtime_info,
    create_client,
    ModelError,
)
from .model.manager import KNOWN_MODELS
from .paths import data_dir, profile_path
from .profile.parser import ProfileError, load_profile
from .runtime import find_free_port, load_or_create_token, write_runtime


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="micro-pen",
        description="Private, local-first form filling.",
    )
    parser.add_argument(
        "--data-dir",
        help="Override the data folder (default: your OS application data folder).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", help="Start the local daemon.")
    serve.add_argument("--port", type=int, default=8765, help="Preferred loopback port.")

    init = subparsers.add_parser("init", help="Create a profile file.")
    init.add_argument("--demo", action="store_true", help="Use fictional demo data.")
    init.add_argument("--force", action="store_true", help="Overwrite an existing profile.")

    subparsers.add_parser("doctor", help="Check the local setup.")
    subparsers.add_parser("token", help="Print the pairing token.")
    subparsers.add_parser("bench", help="Model benchmark (stage 2).")
    subparsers.add_parser("version", help="Print the version.")

    profile = subparsers.add_parser("profile", help="Inspect and manage the profile.")
    profile_sub = profile.add_subparsers(dest="profile_command", required=True)
    show = profile_sub.add_parser("show", help="Show a profile summary and its keys.")
    show.add_argument("--reveal", action="store_true", help="Show sensitive values too.")
    profile_sub.add_parser("keys", help="List all fact keys.")
    profile_sub.add_parser("validate", help="Validate the profile and exit non-zero on errors.")

    model = subparsers.add_parser("model", help="Manage local models and runtimes.")
    model_sub = model.add_subparsers(dest="model_command", required=True)
    model_sub.add_parser("list", help="List downloaded models.")
    model_sub.add_parser("known", help="List known downloadable models with details.")
    model_sub.add_parser("runtimes", help="Detect available runtimes.")
    download = model_sub.add_parser("download", help="Download a known model.")
    download.add_argument("key", help="Model key (e.g., qwen3-4b-q4_k_m).")
    add = model_sub.add_parser("add", help="Download and register a model from Hugging Face.")
    add.add_argument("repo", help="Hugging Face repo (e.g., Qwen/Qwen3-4B-GGUF).")
    add.add_argument("filename", help="GGUF filename in the repo (e.g., qwen3-4b-q4_k_m.gguf).")
    add.add_argument("--key", help="Custom key for the model (default: derived from filename).")
    add.add_argument("--name", help="Display name (default: derived from filename).")
    add.add_argument("--quant", default="Q4_K_M", help="Quantization tag (default: Q4_K_M).")
    add.add_argument("--license", default="Unknown", help="License (default: Unknown).")
    select = model_sub.add_parser("select", help="Set the default model.")
    select.add_argument("name", help="Model name or key.")
    remove = model_sub.add_parser("remove", help="Remove a downloaded model.")
    remove.add_argument("name", help="Model name or key.")
    model_sub.add_parser("chat", help="Chat with the default model.")
    model_sub.add_parser("bench", help="Run benchmark (stage 2).")

    runtime = subparsers.add_parser("runtime", help="Manage local inference runtimes.")
    runtime_sub = runtime.add_subparsers(dest="runtime_command", required=True)
    runtime_sub.add_parser("list", help="List supported runtime types.")
    install = runtime_sub.add_parser("install", help="Install a runtime (Ollama, LM Studio, llama.cpp).")
    install.add_argument("kind", choices=["ollama", "lm-studio", "llama-cpp"], help="Runtime to install.")
    runtime_sub.add_parser("start", help="Start the default runtime with the default model.")
    runtime_sub.add_parser("stop", help="Stop the running runtime.")
    runtime_sub.add_parser("status", help="Show runtime status.")

    doc = subparsers.add_parser("doc", help="Manage document folders and attachments.")
    doc_sub = doc.add_subparsers(dest="doc_command", required=True)
    doc_sub.add_parser("folders", help="List allowed document folders.")
    doc_list = doc_sub.add_parser("list", help="List files in a folder.")
    doc_list.add_argument("path", help="Folder path.")
    doc_list.add_argument("--recursive", action="store_true", default=True)
    doc_list.add_argument("--ext", action="append", help="File extension filter (e.g., .pdf).")
    doc_sub.add_parser("attachments", help="Show the attachments directory path (put files here to upload).")

    fill = subparsers.add_parser("fill", help="Plan and apply a fill from a local form file.")
    fill.add_argument("file", help="HTML file with a form.")
    fill.add_argument("--apply", action="store_true", help="Apply the plan (requires --confirm).")
    fill.add_argument("--confirm", action="store_true", help="Confirm all proposals.")
    fill.add_argument("--out", help="Output file for applied HTML.")

    args = parser.parse_args(argv)
    if args.data_dir:
        os.environ["MICRO_PEN_DATA_DIR"] = str(Path(args.data_dir).expanduser())

    if args.command == "version":
        print(f"micro pen {__version__}")
        return 0

    if args.command == "init":
        target = ensure_profile(demo=args.demo, force=args.force)
        print(f"Profile: {target}")
        if args.demo:
            print("Demo data is fictional. Edit the file to add your own details.")
        else:
            print("Open the file and fill in your details. Keep it private.")
        return 0

    if args.command == "token":
        print(load_or_create_token())
        return 0

    if args.command == "serve":
        return _serve(args.port)

    if args.command == "doctor":
        return _doctor()

    if args.command == "bench":
        print("Benchmark harness lands in stage 2.")
        print("GPU candidates: Qwen3-4B-Instruct, Gemma 3 4B, Granite 4.0 Micro")
        print("CPU candidates: Qwen3-1.7B, Gemma 3 1B, Llama 3.2 1B")
        return 0

    if args.command == "profile" and args.profile_command == "show":
        return _show_profile(reveal=args.reveal)
    if args.command == "profile" and args.profile_command == "keys":
        return _profile_keys()
    if args.command == "profile" and args.profile_command == "validate":
        return _profile_validate()

    if args.command == "model":
        return _model_cmd(args)

    if args.command == "runtime":
        return _runtime_cmd(args)

    if args.command == "doc":
        return _doc_cmd(args)

    if args.command == "fill":
        return _fill_cmd(args)

    parser.print_help()
    return 1


def _serve(port: int) -> int:
    import uvicorn

    from .server import create_app

    ensure_profile()
    token = load_or_create_token()
    chosen = find_free_port(port)
    write_runtime(chosen, token)
    app = create_app()

    print()
    print(f"micro pen daemon {__version__}")
    print(f"  data      {data_dir()}")
    print(f"  profile   {profile_path()}")
    print(f"  listening ws://127.0.0.1:{chosen}/ws")
    print(f"  token     {token}")
    print()
    print("Open the extension side panel and paste the token in Settings.")
    print("Press Ctrl+C to stop.")
    print()

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=chosen,
        log_level="info",
        ws_max_size=20 * 1024 * 1024,
    )
    return 0


def _show_profile(reveal: bool) -> int:
    path = profile_path()
    if not path.is_file():
        print(f"No profile at {path}. Run: micro-pen init")
        return 1
    try:
        profile = load_profile(path)
    except ProfileError as exc:
        print(f"Cannot read profile: {exc}")
        return 1
    summary = profile.summary()
    print(f"Profile:  {summary['path']}")
    print(f"Schema:   {summary['schema']}")
    print(f"Locale:   {summary['locale']}")
    print(f"Name:     {summary.get('name') or '-'}")
    print(f"Email:    {summary.get('email') or '-'}")
    print(f"Facts:    {summary['facts']}")
    if summary["warnings"]:
        print("Warnings:")
        for warning in summary["warnings"]:
            print(f"  - {warning}")
    print("Keys:")
    for key in sorted(profile.facts):
        fact = profile.facts[key]
        if fact.sensitivity == "high" and not reveal:
            value = "(hidden - use --reveal)"
        else:
            value = fact.as_text() or "(empty)"
        print(f"  {key}: {value}")
    return 0


def _profile_keys() -> int:
    path = profile_path()
    if not path.is_file():
        print(f"No profile at {path}. Run: micro-pen init")
        return 1
    try:
        profile = load_profile(path)
    except ProfileError as exc:
        print(f"Cannot read profile: {exc}")
        return 1
    for key in sorted(profile.facts):
        print(key)
    return 0


def _profile_validate() -> int:
    path = profile_path()
    if not path.is_file():
        print(f"No profile at {path}. Run: micro-pen init")
        return 1
    try:
        profile = load_profile(path)
    except ProfileError as exc:
        print(f"Invalid profile: {exc}")
        return 1
    if profile.warnings:
        print("Warnings:")
        for w in profile.warnings:
            print(f"  - {w}")
        return 1
    print(f"Profile valid: {len(profile.facts)} facts")
    return 0


def _model_known() -> int:
    from .model.manager import KNOWN_MODELS
    print("Known downloadable models:\n")
    for key, spec in KNOWN_MODELS.items():
        size_mb = spec.get("size_approx_mb", 0)
        print(f"  Key:         {key}")
        print(f"  Name:        {spec['name']}")
        print(f"  File:        {spec['filename']}")
        print(f"  Size:        ~{size_mb} MB")
        print(f"  Quantization: {spec['quantization']}")
        print(f"  Runtime:     {spec['runtime_kind'].value}")
        print(f"  License:     {spec.get('licence', 'Unknown')}")
        print(f"  Description: {spec.get('description', '')}")
        print(f"  Source:      {spec['url']}")
        print()
    print("Usage: micro-pen model download <key>")
    _print_more_models_hint()
    return 0


def _print_more_models_hint() -> None:
    print()
    print("💡 More open models can be downloaded from Hugging Face:")
    print("   https://huggingface.co/models?library=gguf&sort=downloads")
    print("   Use 'micro-pen model add <repo> <filename>' to add any GGUF model.")


def _model_add(args, manager: ModelManager) -> int:
    """Download a GGUF model from Hugging Face and register it."""
    import hashlib
    import urllib.request
    from pathlib import Path

    repo = args.repo
    filename = args.filename
    key = args.key or filename.replace(".gguf", "").replace(".GGUF", "")
    name = args.name or key.replace("-", " ").replace("_", " ").title()
    quant = args.quant
    license = args.license

    # Construct Hugging Face URL
    url = f"https://huggingface.co/{repo}/resolve/main/{filename}"
    dest = manager.models_dir / filename

    if dest.exists():
        print(f"File already exists: {dest}")
        # Still register if not registered
        existing = manager.get_model(filename)
        if existing:
            print(f"Already registered as: {existing.name}")
            return 0

    print(f"Downloading from {url}...")
    print(f"Destination: {dest}")

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "micro-pen/0.1"})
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
                    if total > 0:
                        pct = downloaded * 100 // total
                        print(f"\r  {pct}% ({downloaded // 1024 // 1024} / {total // 1024 // 1024} MB)", end="", flush=True)
                    else:
                        print(f"\r  {downloaded // 1024 // 1024} MB downloaded", end="", flush=True)
    except Exception as e:
        if dest.exists():
            dest.unlink()
        print(f"\n  Error: {e}")
        return 1

    # Compute SHA256
    sha256 = None
    if dest.exists():
        h = hashlib.sha256()
        with dest.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        sha256 = h.hexdigest()

    # Register in manager
    model_info = manager._registry[key] = manager._registry.get(key)
    # We need to add a method to ModelManager for custom registration
    # For now, let's manually create and save
    from .model.manager import ModelInfo
    from .model.runtime import RuntimeKind

    info = ModelInfo(
        name=name,
        filename=filename,
        size_bytes=dest.stat().st_size,
        runtime_kind=RuntimeKind.OLLAMA,  # Default to Ollama-compatible
        quantization=quant,
        source_url=url,
        sha256=sha256,
        licence=license,
        description=f"Custom model from {repo}",
        is_default=len(manager._registry) == 1,
    )
    manager._registry[key] = info
    manager._save_registry()

    print(f"\n  ✓ Done: {info.name} ({info.size_bytes // 1024 // 1024} MB)")
    print(f"  Key: {key}")
    print(f"  Registered and ready to use with 'micro-pen model select {key}'")
    _print_more_models_hint()
    return 0


def _model_cmd(args) -> int:
    manager = ModelManager()
    if args.model_command == "list":
        models = manager.list_models()
        if not models:
            print("No models downloaded. Use 'micro-pen model download <key>'.")
            return 0
        for m in models:
            default = " (default)" if m.is_default else ""
            print(f"  {m.name} [{m.filename}] {m.size_bytes // 1024 // 1024} MB {m.quantization}{default}")
        return 0

    if args.model_command == "known":
        return _model_known()

    if args.model_command == "runtimes":
        runtimes = detect_runtimes(include_cloud=True)
        if not runtimes:
            print("No runtimes detected. Install Ollama, LM Studio, or llama.cpp server.")
            return 0
        for r in runtimes:
            warning = " [CLOUD - data leaves your machine]" if r.requires_warning else ""
            print(f"  {r.kind.value}: {r.name} at {r.base_url} (device: {r.device or 'unknown'}){warning}")
            if r.models:
                for m in r.models[:5]:
                    print(f"    - {m}")
                if len(r.models) > 5:
                    print(f"    ... and {len(r.models) - 5} more")
        return 0

    if args.model_command == "download":
        print(f"Downloading {args.key}...")
        try:
            def progress(downloaded, total):
                if total > 0:
                    pct = downloaded * 100 // total
                    print(f"\r  {pct}% ({downloaded // 1024 // 1024} / {total // 1024 // 1024} MB)", end="", flush=True)
                else:
                    print(f"\r  {downloaded // 1024 // 1024} MB downloaded", end="", flush=True)
            model_info = manager.download_model(args.key, progress_callback=progress)
            print(f"\n  Done: {model_info.name} ({model_info.size_bytes // 1024 // 1024} MB)")
            _print_more_models_hint()
            return 0
        except Exception as e:
            print(f"\n  Error: {e}")
            return 1

    if args.model_command == "add":
        return _model_add(args, manager)

    if args.model_command == "select":
        from .model.manager import select_model

        runtime, runtime_model, ok = select_model(manager, args.name)
        if ok:
            m = manager.get_default_model()
            name = m.name if m else runtime_model or args.name
            print(f"Default model: {name}")
            return 0
        print(f"Model not found: {args.name}")
        return 1

    if args.model_command == "remove":
        if manager.remove_model(args.name):
            print(f"Removed: {args.name}")
            return 0
        print(f"Model not found: {args.name}")
        return 1

    if args.model_command == "chat":
        from .model.chat import ModelChat
        from .profile.parser import load_profile

        profile = None
        try:
            profile = load_profile(profile_path())
        except Exception:
            pass

        chat = ModelChat(profile, data_dir())
        print(f"Chatting with {chat.status()}. Ctrl+C to exit.")
        while True:
            try:
                user = input("> ")
                if not user.strip():
                    continue
                reply = chat.reply(user)
                print(reply)
            except (KeyboardInterrupt, EOFError):
                print()
                break
            except Exception as e:
                print(f"Error: {e}")
        return 0

    if args.model_command == "bench":
        print("Benchmark harness lands in stage 2.")
        return 0

    return 1


def _runtime_cmd(args) -> int:
    """Manage local inference runtimes (Ollama, LM Studio, llama.cpp)."""
    import subprocess
    import sys
    import platform
    from pathlib import Path

    if args.runtime_command == "list":
        print("Supported runtimes:")
        print("  ollama       - Ollama (https://ollama.com) - Recommended, easy install")
        print("  lm-studio    - LM Studio (https://lmstudio.ai) - GUI + API server")
        print("  llama-cpp    - llama.cpp server (https://github.com/ggerganov/llama.cpp) - Lightweight")
        return 0

    if args.runtime_command == "install":
        kind = args.kind
        system = platform.system().lower()

        if kind == "ollama":
            if system == "linux":
                print("Installing Ollama...")
                print("Run: curl -fsSL https://ollama.com/install.sh | sh")
                print("Then start with: ollama serve")
                return 0
            elif system == "darwin":
                print("Install Ollama from https://ollama.com/download or: brew install ollama")
                return 0
            elif system == "windows":
                print("Download Ollama from https://ollama.com/download/windows")
                return 0
        elif kind == "lm-studio":
            print("LM Studio is a GUI application. Download from https://lmstudio.ai")
            print("After installing, enable 'Developer' mode and start the local server.")
            return 0
        elif kind == "llama-cpp":
            print("llama.cpp server requires building from source or downloading a release.")
            print("See: https://github.com/ggerganov/llama.cpp")
            print("Quick start (Linux/macOS):")
            print("  git clone https://github.com/ggerganov/llama.cpp")
            print("  cd llama.cpp && make LLAMA_CURL=1")
            print("  ./server -m <model.gguf> -c 4096")
            return 0

        print(f"Install instructions for {kind} not available for {system}.")
        return 1

    if args.runtime_command == "start":
        # Start the default runtime with the default model
        from .model import detect_runtimes, create_client
        from .model.manager import ModelManager

        runtimes = detect_runtimes()
        if not runtimes:
            print("No runtime detected. Install one first:")
            print("  micro-pen runtime install ollama")
            return 1

        manager = ModelManager()
        default_model = manager.get_default_model()
        if not default_model:
            print("No default model selected. Download and select one first:")
            print("  micro-pen model download qwen3-4b-q4_k_m")
            print("  micro-pen model select qwen3-4b-q4_k_m")
            return 1

        # For now, just show how to start the server
        runtime = runtimes[0]
        model_path = manager.get_model_path(default_model.name)
        print(f"To start {runtime.name} with {default_model.name}:")
        if runtime.kind.value == "ollama":
            print(f"  ollama serve &")
            print(f"  ollama create micro-pen-model -f '{model_path}'")
            print(f"  ollama run micro-pen-model")
        elif runtime.kind.value == "llama_cpp":
            print(f"  llama-server -m '{model_path}' -c 4096 --host 127.0.0.1 --port 8080")
        else:
            print(f"  Start {runtime.name} and load the model manually.")
        return 0

    if args.runtime_command == "stop":
        print("Runtime stop not yet implemented. Kill the process manually (ollama, llama-server, etc.)")
        return 0

    if args.runtime_command == "status":
        from .model import detect_runtimes
        from .model.manager import ModelManager

        runtimes = detect_runtimes(include_cloud=True)
        if not runtimes:
            print("No runtimes detected.")
        else:
            for r in runtimes:
                status = "running" if r.models else "no models loaded"
                print(f"  {r.kind.value}: {r.name} at {r.base_url} ({status})")
                if r.models:
                    for m in r.models[:3]:
                        print(f"    - {m}")

        manager = ModelManager()
        default = manager.get_default_model()
        if default:
            print(f"\nDefault model: {default.name} ({default.filename})")
        else:
            print("\nNo default model selected.")
        return 0

    return 1


def _doc_cmd(args) -> int:
    if args.doc_command == "folders":
        try:
            profile = load_profile(profile_path())
            if not profile.documents:
                print("No document folders configured. Add to profile.md under 'documents:'.")
                return 0
            for d in profile.documents:
                status = "granted" if d.granted else "pending"
                print(f"  {d.label}: {d.path} [{status}]")
        except ProfileError as e:
            print(f"Error: {e}")
            return 1
        return 0

    if args.doc_command == "list":
        from pathlib import Path
        path = Path(args.path).expanduser()
        if not path.exists() or not path.is_dir():
            print(f"Not a directory: {path}")
            return 1
        extensions = set(args.ext or [])
        for entry in path.rglob("*") if args.recursive else path.iterdir():
            if not entry.is_file():
                continue
            if extensions and entry.suffix.lower() not in extensions:
                continue
            stat = entry.stat()
            print(f"  {entry.name} ({stat.st_size} bytes)")
        return 0

    if args.doc_command == "attachments":
        from .paths import attachments_dir
        path = attachments_dir()
        print(f"Attachments directory: {path}")
        print("Place files you want to upload in this directory.")
        print("The agent will look here for file upload fields.")
        if path.exists():
            for entry in path.rglob("*"):
                if entry.is_file():
                    stat = entry.stat()
                    print(f"  {entry.name} ({stat.st_size} bytes)")
        else:
            print("  (empty)")
        return 0

    return 1


def _fill_cmd(args) -> int:
    from pathlib import Path
    from .fill.mapper import Mapper
    from .profile.parser import load_profile

    file_path = Path(args.file).expanduser()
    if not file_path.is_file():
        print(f"File not found: {file_path}")
        return 1

    html = file_path.read_text(encoding="utf-8")
    profile = load_profile(profile_path())
    mapper = Mapper(profile)
    print(f"Would fill form from {file_path}")
    print("Full form parsing requires the browser extension (reader.ts).")
    print("Use 'micro-pen serve' and the extension side panel for real fills.")
    return 0


def _doctor() -> int:
    ok = True
    print(f"micro pen {__version__}")
    print(f"  python    {platform.python_version()} ({sys.executable})")
    print(f"  system    {platform.system()} {platform.release()}")
    folder = data_dir()
    print(f"  data      {folder}")
    try:
        probe = folder / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        print("  [ok] data folder is writable")
    except OSError as exc:
        ok = False
        print(f"  [warn] data folder is not writable: {exc}")

    path = profile_path()
    if not path.is_file():
        print("  [warn] no profile yet - run 'micro-pen init'")
        ok = False
    else:
        try:
            profile = load_profile(path)
            print(f"  [ok] profile readable ({len(profile.facts)} facts)")
            for warning in profile.warnings:
                print(f"  [warn] {warning}")
        except ProfileError as exc:
            ok = False
            print(f"  [warn] profile error: {exc}")

    try:
        free = find_free_port(8765, 1) == 8765
    except RuntimeError:
        free = False
    print(f"  [{'ok' if free else 'warn'}] port 8765 {'is free' if free else 'is busy'}")

    print("  local model runtimes:")
    runtimes = detect_runtimes(include_cloud=True)
    if not runtimes:
        print("    [--] none detected")
    for r in runtimes:
        status = "ok" if not r.requires_warning else "warn"
        warning = " [CLOUD - data leaves your machine]" if r.requires_warning else ""
        models_str = f", {len(r.models)} model(s)" if r.models else ""
        print(f"    [{status}] {r.name} at {r.base_url} (device: {r.device or 'unknown'}){models_str}{warning}")

    manager = ModelManager()
    models = manager.list_models()
    default = manager.get_default_model()
    if models:
        print(f"  [ok] {len(models)} model(s) downloaded, default: {default.name if default else 'none'}")
    else:
        print("  [--] no models downloaded")
        print("         Run 'micro-pen model download <key>' to get one.")
        print(f"         Known: {', '.join(KNOWN_MODELS.keys())}")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())