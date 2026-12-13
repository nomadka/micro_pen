# Roadmap

The project moves in small, reviewable stages. A stage is done when its
acceptance checks pass and the status files in `micro_pen_meta/` are updated.

## Stage 0 — discovery

**Done.**

- Confirmed local-first requirements and safety rules.
- Chose a loopback daemon plus a browser extension.
- Chose Chrome side panel and Firefox sidebar.
- Chose plain Markdown profiles as the source of truth.
- Chose deterministic mapping first, local model second.
- Named the first three model candidates.
- Verified Linux, Python 3.14, Node 22, Chromium and Firefox.

## Stage 1 — foundation

**Done.** See
[`micro_pen_meta/stages/stage-01-scaffold.md`](../micro_pen_meta/stages/stage-01-scaffold.md).

Scope:

- cross-platform paths and first-run profile creation;
- YAML frontmatter profile parser with provenance and sensitivity;
- separate given/middle/family names and full-name composition;
- deterministic field registry and fill planner;
- Chrome and Firefox extension with a review-first side panel;
- local WebSocket protocol with token and Origin checks;
- deterministic chat commands;
- screenshot capture and SQLite audit log with high-sensitivity redaction;
- documentation, meta status and tests.

Acceptance checks:

- [x] Demo profile parses; template profile parses.
- [x] Common fields map correctly; consent, checkboxes, passwords, payment and
  file uploads are refused.
- [x] High-sensitivity rows require per-use approval.
- [x] Chrome and Firefox builds succeed.
- [x] Chrome extension connects to the daemon and completes profile/chat calls.
- [x] Daemon WebSocket flow plans, verifies and stores a screenshot.
- [x] Firefox lint has zero errors.
- [x] No automatic submit path exists.

## Stage 2 — local model and documents

**Next.**

Goals:

1. **Model runtime adapter.** Detect and talk to a local Ollama, LM Studio or
   llama.cpp server on `127.0.0.1`. Also support opt-in cloud runtimes with
   explicit per-connection warnings. Never fall back to cloud silently. Always
   prefer local runtime for high-sensitivity data. Try VRAM first, fall back to
   CPU; surface where the model is running to the user.
2. **Benchmark harness (deferred to later sub-stage).** A reproducible set of
   form snapshots and expected mappings. Measure field accuracy, refusal
   accuracy, latency, memory and CPU use on this machine. Produce a short
   report in `micro_pen_meta/`.
3. **Default model choice.** Benchmark the three candidates and pick a default
   plus a smaller CPU fallback.
4. **Model-assisted mapping.** Use the model only for fields the deterministic
   mapper leaves unresolved. Constrain its output with a JSON schema. Validate
   every proposal in Python. It gets no tools and cannot apply actions.
5. **Document reading and upload.** A folder allowlist with read-only access,
   explicit per-use grants, and a preview of what will be read. For file upload
   fields, the agent identifies the right document from allowed directories and
   prompts the user if no related document exists. Documents remain references
   in the profile; no silent scanning.
6. **Chat.** Replace the deterministic fallback with a local conversation that
   can explain plans and profile values, while still refusing unsafe actions.
7. **CLI interface.** The entire agent (profile, fill, model, documents, chat)
   must be usable from a terminal for programmers.
8. **Model management in micro pen.** User selects and downloads models through
   the micro pen interface (CLI and panel). Weights stored in a freely
   accessible path under the micro pen data directory. User can download
   multiple models and switch between them. No external provider UIs required.
9. **Docs and meta.** Update install, privacy, how-it-works, profile and the
   stage-2 status file.

Acceptance checks:

- [ ] The daemon works with no model installed (deterministic fallback).
- [ ] A model can be selected and tested entirely offline.
- [ ] Benchmark results and the chosen default are recorded (later sub-stage).
- [ ] Model output cannot bypass sensitivity, refusal or review rules.
- [ ] The model has no network, file or browser tools.
- [ ] Document access requires an explicit folder grant and is read-only.
- [ ] File upload: agent proposes document from allowed folders, prompts if none.
- [ ] Only payment checkboxes are refused; other checkboxes are handled.
- [ ] Cloud runtime opt-in with explicit warning every connection.
- [ ] VRAM preferred, CPU fallback; user informed of runtime device.
- [ ] Full CLI access to all daemon features.
- [ ] Model download/management via micro pen CLI and panel.
- [ ] Existing stage-1 tests still pass.
- [ ] Chrome and Firefox builds still work.

### Model candidates

| Candidate | Family | Intended role |
| --- | --- | --- |
| Qwen3-4B | Qwen3 | Strong multilingual / instruction baseline |
| Gemma 3 4B | Gemma 3 | Compact general-purpose baseline |
| Granite 4.0 Micro | IBM Granite 4 | Small enterprise-oriented baseline |

Exact quantised files and licences will be recorded with the benchmark. The
harness must also support a smaller CPU-only fallback; the initial candidates
are sized for the 4 GB GPU on the development machine.

Metrics:

- exact field-key match;
- correct value selection;
- correct refusal on unsafe/ambiguous fields;
- JSON validity;
- median and 95th-percentile latency;
- peak RAM and VRAM;
- model download size;
- licence and redistribution notes.

## Stage 3 — documents and richer forms

Planned:

- file uploads with a conscious per-upload chooser and no silent attachment;
- multi-page and multi-step forms;
- editable values directly in the review card;
- opt-in, local site memory for recurring forms;
- better radio/checkbox-group handling while keeping consent and checkboxes
  human-controlled;
- document extraction with page-level provenance, so a proposed value can cite
  the exact source;
- clearer handling of "prefer not to say" and jurisdiction-specific choices.

No automatic submission is planned. If a future opt-in submission feature is
ever added, a screenshot and a second explicit confirmation must precede it.

## Stage 4 — packaging and reach

Planned:

- signed Chrome and Firefox packages;
- Windows and macOS installers or a guided launcher;
- update mechanism that does not phone home;
- accessibility review and keyboard navigation;
- performance work on low-end CPUs;
- translations of the interface and field synonyms;
- optional encrypted local storage.

Safari is deferred. Chrome and Firefox are the supported browsers for now.

## Explicitly out of scope

- Cloud sync, accounts or telemetry.
- PyTorch, Electron or a bundled GPU runtime.
- Filling passwords, payment data or consent.
- Automatic form submission.
- Reading folders the user has not allowed.
- Sending page content or profile facts to a remote service.

## Open questions

1. Which quantised model files are practical to redistribute, and under what
   licences?
2. Should the default model ship with the app, download on first run, or use an
   already-installed runtime?
3. How should opt-in site memory be stored and expired?
4. Should the audit database and screenshots be encrypted at rest by default?
5. What is the minimum acceptable Windows and macOS test matrix?

Answers belong in `micro_pen_meta/DECISIONS.md` when they are settled.
