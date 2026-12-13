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

    profile = subparsers.add_parser("profile", help="Inspect the profile.")
    profile_sub = profile.add_subparsers(dest="profile_command", required=True)
    show = profile_sub.add_parser("show", help="Show a profile summary and its keys.")
    show.add_argument("--reveal", action="store_true", help="Show sensitive values too.")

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
    for name, url, list_key in (
        ("Ollama", "http://127.0.0.1:11434/api/tags", "models"),
        ("LM Studio", "http://127.0.0.1:1234/v1/models", "data"),
        ("llama.cpp", "http://127.0.0.1:8080/health", None),
    ):
        available, detail = _probe(url, list_key)
        if available:
            print(f"    [ok] {name}: {detail}")
        else:
            print(f"    [--] {name}: not running")
    print("  [--] model integration arrives in stage 2")
    return 0 if ok else 1


def _probe(url: str, list_key: str | None) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=0.5) as response:
            if response.status != 200:
                return False, ""
            body = response.read(64 * 1024)
    except Exception:
        return False, ""
    if not list_key:
        return True, "reachable"
    try:
        data = json.loads(body)
    except ValueError:
        return True, "reachable"
    items = data.get(list_key) if isinstance(data, dict) else None
    if isinstance(items, list):
        return True, f"{len(items)} model(s)"
    return True, "reachable"


if __name__ == "__main__":
    raise SystemExit(main())
