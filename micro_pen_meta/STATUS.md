# Status

**As of:** 2026-12-13
**Stage:** 1 — foundation — **complete**
**Next stage:** 2 — local model, benchmark, document access, CLI, model management

## What works

- Local daemon on `127.0.0.1` with a generated pairing token, loopback Host
  guard and extension-Origin check.
- Markdown/YAML profile parsing with provenance, sensitivity and warnings.
- Separate given/middle/family names, explicit full name and `order` support.
- Deterministic field mapping for 23 identity, contact, address, work and
  "About me" fields.
- Autocomplete, identifier-alias and label-synonym matching.
- Real dropdown/radio option matching, country lookup and locale-aware dates.
- Refusal rules for passwords, payment data, identity numbers, consent,
  **payment checkboxes** and file uploads.
- **Other checkboxes handled (proposed from profile preferences, user reviews).**
- Chrome side panel and Firefox sidebar built from one WXT source tree.
- Review card with per-row selection; high-sensitivity rows start unticked.
- Native value setting, `input`/`change` events and read-back verification.
- Screenshot capture after apply; PNG validation, hashing and local storage.
- SQLite audit log with high-sensitivity value redaction.
- Deterministic chat commands: help, status, profile, privacy, fill,
  screenshot and permissions.
- Cross-platform data paths via `platformdirs`.
- MIT licence (root `LICENSE`, declared in `daemon/pyproject.toml`).
- User docs, developer docs, feature list and this meta folder.

## Verification results

| Check | Command | Result |
| --- | --- | --- |
| Python tests | `cd daemon && pytest -q` | 39 passed, 1 third-party deprecation warning |
| CLI smoke | `micro-pen version/init/profile show/doctor/token` | OK |
| Template parse | `ensure_profile()` + `load_profile()` | 21 facts, no warnings |
| Daemon WebSocket E2E | `python scripts/smoke.py` | health, auth, ping, profile, plan, verify, screenshot, chat all OK |
| Chrome build | `npm run build` | OK, 31.98 kB total |
| Firefox build | `npm run build:firefox` | OK, 32.14 kB total |
| TypeScript | `npm run compile` | OK |
| Firefox lint | `web-ext lint` | 0 errors, 1 Android minimum-version warning |
| Chrome extension E2E | `python scripts/smoke.py --chrome` | loaded service worker, connected, 21 facts, chat reply OK |
| Reader/apply E2E | `python scripts/reader_smoke.py` | 10 fields collected, 8 applied/verified on a real local form |
| Remote push | `git push origin main` | `main` tracks github.com/nomadka/micro_pen |

The E2E checks ran on Linux with Chromium 159.0.8154.58 and Firefox 161.0.1.
The Python environment is 3.14.4 at `/home/nomad/codebase/projects/micro_pen/micro_pen`.
Node is 22.22.1.

## Known issues and limits

- Windows and macOS have not been exercised end-to-end on this machine.
- No local model yet; chat is deterministic and field matching is rule-based.
- No document reading, folder allowlist or file upload.
- No per-site memory and no multi-page form handling.
- Firefox is a temporary add-on until a signed build exists.
- Extension token is stored in local extension storage, not the OS keychain.
- `pytest` shows a third-party `httpx`/Starlette deprecation warning; tests pass.
- Firefox lint warns that Android 140 is below the data-collection permission
  minimum (142). Android is not a target.

## Important paths

- Repository: `/home/nomad/codebase/projects/micro_pen`
- Virtualenv: `/home/nomad/codebase/projects/micro_pen/micro_pen`
- Python package: `daemon/src/micropen`
- Extension source: `extension/entrypoints`
- Chrome output: `extension/.output/chrome-mv3`
- Firefox output: `extension/.output/firefox-mv3`
- Docs: `docs/`
- Meta: `micro_pen_meta/`

## Next actions

1. Start stage 2 with expanded scope:
   - Model runtime adapter (Ollama, LM Studio, llama.cpp + opt-in cloud with warnings)
   - VRAM-first with CPU fallback; device visibility in UI/CLI
   - Full CLI interface for all daemon features
   - Model management inside micro pen (download/select/switch via CLI/panel)
   - Document reading + file upload (agent proposes from allowed folders)
   - Checkbox handling: only payment checkboxes refused
   - Benchmark harness (deferred sub-stage)
   - Local chat with model
2. Test the daemon and extension on Windows and macOS when those machines are
   available.
3. Decide how model files are obtained and licensed (see `DECISIONS.md`).
