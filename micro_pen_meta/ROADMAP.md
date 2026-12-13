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
- [x] Passwords, payment data, consent, **checkboxes and uploads are refused**.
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

1. Runtime adapter for Ollama, LM Studio and llama.cpp on loopback. Also support
   opt-in cloud runtimes with explicit per-connection warnings. Prefer local.
   Try VRAM first, fall back to CPU; surface device to user.
2. Runtime discovery and `micro-pen doctor` model details.
3. Benchmark fixtures: form snapshots + expected mappings/refusals (deferred sub-stage).
4. Benchmark runner with accuracy, refusal, JSON validity, latency, RAM (deferred).
5. Benchmark Qwen3-4B, Gemma 3 4B and Granite 4.0 Micro (deferred).
6. Choose default model and CPU fallback; record licences.
7. JSON-schema-constrained proposal endpoint.
8. Deterministic validation of every model proposal.
9. Model chat with deterministic fallback.
10. Folder allowlist, read-only document access, per-use grants.
11. Document reference preview (what will be read, why).
12. File upload: agent identifies document from allowed folders, prompts if none.
13. Checkbox handling: only payment checkboxes refused; other checkboxes handled.
14. Full CLI interface for all daemon features.
15. Model management in micro pen: download/select/switch models via CLI and panel,
    weights stored in micro pen data directory.
16. Update privacy/how-it-works/install/docs and stage-2 meta files.

### Acceptance checks

- [ ] No model is required for the app to work.
- [ ] No cloud fallback exists without explicit opt-in and warning.
- [ ] Model output cannot bypass refusal, sensitivity or review rules.
- [ ] Model has no tools and cannot execute or submit.
- [ ] Benchmark accuracy, refusal, JSON validity, latency and memory recorded (later).
- [ ] Default model and fallback chosen with licence notes.
- [ ] Folder access is explicit, read-only and revocable.
- [ ] File upload proposes document from allowed folders, prompts if none.
- [ ] Only payment checkboxes refused; other checkboxes handled.
- [ ] Cloud runtime opt-in with explicit warning every connection.
- [ ] VRAM preferred, CPU fallback; user informed of runtime device.
- [ ] Full CLI access to all daemon features.
- [ ] Model download/management via micro pen CLI and panel.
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
