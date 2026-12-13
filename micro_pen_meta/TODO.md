# TODO

Prioritised open work. Check items off only with evidence in `STATUS.md` or a
stage file.

## P0 — before handing over

- [x] Connect the GitHub remote and push the initial stage-1 commit.
- [x] MIT `LICENSE` added with the GitHub repository; `pyproject.toml`
  declares MIT.
- [ ] User review of the stage-1 UI and rules.

## P1 — stage 2

- [ ] Model runtime adapter: Ollama `/api`, LM Studio `/v1`, llama.cpp server.
- [ ] Cloud runtime opt-in: OpenAI-compatible endpoint with explicit per-connection warning.
- [ ] VRAM-first load with CPU fallback; surface device in UI/CLI (`doctor`, panel status).
- [ ] Runtime discovery and `micro-pen doctor --model` details.
- [ ] Benchmark fixtures: form snapshots + expected mappings/refusals (deferred sub-stage).
- [ ] Benchmark runner with accuracy, refusal, JSON validity, latency, RAM (deferred).
- [ ] Benchmark Qwen3-4B, Gemma 3 4B and Granite 4.0 Micro (deferred).
- [ ] Choose default model and CPU fallback; record licences.
- [ ] JSON-schema-constrained proposal endpoint.
- [ ] Deterministic validation of every model proposal.
- [ ] Model chat with deterministic fallback.
- [ ] Folder allowlist, read-only document access, per-use grants.
- [ ] Document reference preview (what will be read, why).
- [ ] File upload: agent identifies document from allowed folders, prompts if none.
- [ ] Checkbox handling: only payment checkboxes refused; other checkboxes handled.
- [ ] Full CLI interface for all daemon features (profile, fill, model, docs, chat, bench).
- [ ] Model management in micro pen: download/select/switch models via CLI and panel,
    weights stored in micro pen data directory.
- [ ] **Date format handling**: detect format from placeholder/pattern/locale; format ISO profile dates accordingly; user confirmation in review panel.
- [ ] **Optional fields tracking**: distinguish required vs optional; omit optional if no data; show completion % in panel.
- [ ] Update privacy/how-it-works/install docs and stage-2 meta files.

## P1 — quality and safety

- [ ] Broaden reader DOM tests to more field layouts (Playwright or jsdom).
- [ ] Test the apply/verify path with a real toolbar click and activeTab grant.
- [ ] Audit database schema version/migration strategy.
- [ ] More field registry coverage and more label sources.
- [ ] Improve activeTab UX: detect missing tab grant and show a clear action.
- [ ] Add a visible "no screenshot captured" state with retry button.
- [ ] Test high-sensitivity confirmation on a real form.
- [ ] Verify profile warnings appear in the panel, not only CLI.
- [ ] Add a `micro-pen profile check` command with non-zero exit on errors.
- [ ] Decide whether screenshots should be full-page or viewport-only; document
  the current viewport behaviour.

## P2 — hardening

- [ ] Windows and macOS end-to-end test matrix (or CI).
- [ ] Windows ACL handling for the data folder.
- [ ] Rate/connection limits on the WebSocket.
- [ ] Optional encryption at rest for audit/screenshots.
- [ ] Remove `tabs` permission if a narrower approach works.
- [ ] Extension token: OS keychain or session-only option.
- [ ] Auto-detect the daemon port without weakening auth.
- [ ] Signed Chrome and Firefox packages.
- [ ] Accessibility pass: keyboard navigation, focus, screen-reader labels.
- [ ] UI translations and more language synonyms.
- [ ] Performance budget on low-end CPUs.
- [ ] **Panel UI: Completion progress bar** — show required/optional field completion %, warning badge for incomplete required fields.
- [ ] **Panel UI: Date format preview** — show formatted date with source (placeholder/pattern/locale), allow user override.

## P3 — stage 3+

- [ ] File uploads with a per-file chooser.
- [ ] Multi-page/multi-step forms.
- [ ] Editable review values.
- [ ] Opt-in local site memory.
- [ ] Page-level document citations.
- [ ] Full-page screenshot option and redaction tools.
- [ ] Optional second-confirmation submission flow, if ever requested.

## Done recently

- [x] GitHub remote connected as `nomadka`; stage 1 pushed on `main`.
- [x] Stage-1 daemon modules, profile schema/parser/registry, mapper,
  formatters, audit, chat, server, CLI.
- [x] 39-test pytest suite.
- [x] WXT extension with Chrome side panel and Firefox sidebar.
- [x] Icons generated without external image libraries.
- [x] Chrome extension E2E against the real daemon.
- [x] Firefox lint with zero errors.
- [x] User docs, feature list, meta status, roadmap, decisions.
