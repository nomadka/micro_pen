# Roadmap

Detailed user-facing plan: [`../docs/roadmap.md`](../docs/roadmap.md). This file
tracks stage state and acceptance checks.

## Stage 0 — discovery — done

- Requirements gathered.
- Architecture selected: loopback daemon + browser extension.
- Chrome side panel and Firefox sidebar chosen.
- Three model candidates named: Qwen3-4B, Gemma 3 4B, Granite 4.0 Micro.
- Environment verified.

## Stage 1 — foundation — done (2026-12-13)

### Delivered

- Cross-platform paths and first-run profile bootstrap.
- Profile schema, parser, registry and fill mapper.
- FastAPI/uvicorn daemon with token auth and loopback guards.
- Audit log, screenshot storage and deterministic chat.
- WXT extension for Chrome and Firefox with review-first panel.
- Docs, feature list and meta status.
- 39 pytest tests, both extension builds, Chrome E2E smoke test.

### Acceptance checks

- [x] Demo and template profiles parse.
- [x] Names remain separate and compose correctly in both orders.
- [x] High-sensitivity facts require per-use approval.
- [x] Passwords, payment data, consent, checkboxes and uploads are refused.
- [x] Chrome and Firefox builds succeed.
- [x] Extension service worker connects to the daemon.
- [x] Plan, verification, screenshot and chat work over the real protocol.
- [x] Firefox lint has zero errors.
- [x] No submit code path exists.
- [ ] Windows and macOS end-to-end runs. Deferred until hardware/CI exists.

### Evidence

- [`stages/stage-01-scaffold.md`](stages/stage-01-scaffold.md)
- [`sessions/2026-12-13-stage-1.md`](sessions/2026-12-13-stage-1.md)

## Stage 2 — local model and documents — next

### Work items

1. Runtime adapter for Ollama, LM Studio and llama.cpp on loopback.
2. Offline benchmark harness with fixed fixtures and a recorded report.
3. Benchmark three candidates; choose default and CPU fallback.
4. Model-assisted mapping for low-confidence/unresolved fields.
5. JSON-schema-constrained output and Python validation.
6. Local chat with the model; deterministic fallback stays.
7. Folder allowlist and read-only document access with per-use grants.
8. Docs, privacy review and meta updates.

### Acceptance checks

- [ ] No model is required for the app to work.
- [ ] No cloud fallback exists.
- [ ] Model output cannot bypass refusal, sensitivity or review rules.
- [ ] Model has no tools and cannot execute or submit.
- [ ] Benchmark accuracy, refusal, JSON validity, latency and memory recorded.
- [ ] Default model and fallback chosen with licence notes.
- [ ] Folder access is explicit, read-only and revocable.
- [ ] Stage-1 tests and both builds still pass.

## Stage 3 — richer forms and documents — later

- File uploads with a per-file chooser.
- Multi-page forms.
- Editable review values.
- Opt-in site memory.
- Page-level document citations.
- Better choice-group handling while preserving human consent.

## Stage 4 — packaging — later

- Signed Chrome/Firefox packages.
- Windows/macOS installers and test matrix.
- Local update flow without telemetry.
- Accessibility, translations and optional encrypted storage.

## Out of scope

Cloud sync, accounts, telemetry, PyTorch, Electron, automatic submission,
password/payment/consent filling, reading ungranted folders.
