# Decisions

Durable choices and why they were made. Add an entry when a decision would be
expensive to reverse. Status is `accepted` unless marked otherwise.

## D-001 — Local daemon plus browser extension

**Accepted 2026-12-13.**

A browser extension cannot safely read arbitrary local files, and a local daemon
cannot draw a side panel. Split the work:

- daemon owns the profile, matching, audit and (later) the model;
- extension owns page access and the review UI;
- one JSON protocol over a loopback WebSocket.

**Consequences:** two install steps, one extra process, a pairing token, and a
protocol to version. In exchange, the browser code stays small and the security
rules live in one auditable place.

## D-002 — Chrome side panel and Firefox sidebar

**Accepted 2026-12-13.**

Use Chrome `side_panel` and Firefox `sidebar_action`. Both keep the form visible
beside the review card, which is the core workflow.

**Consequences:** Safari is deferred; Firefox requires 140+ for the manifest
data-collection declaration. Firefox builds are temporary add-ons until signed.

## D-003 — WXT + TypeScript, no UI framework

**Accepted 2026-12-13.**

WXT produces both targets from one source tree. The panel uses plain DOM APIs
and CSS. There is no React/Preact runtime and no remote asset.

**Consequences:** small builds and no framework churn. UI code is explicit;
shared components must be hand-rolled later if needed.

## D-004 — Markdown profile is canonical

**Accepted 2026-12-13.**

Facts live in YAML frontmatter in `profile.md`; free text lives in Markdown
sections. SQLite is an audit/cache store, never the source of truth.

**Consequences:** users can edit and back up their data with ordinary tools; no
export step. Schema changes need parser migration care. Secrets must not be put
in the profile.

## D-005 — Separate name parts

**Accepted 2026-12-13.**

Store `given`, `middle`, `family`, `suffix` and `preferred` separately, with an
optional explicit `full` and an `order` setting.

**Consequences:** forms asking for parts and forms asking for a full name both
work. Composition must respect cultural order; an explicit full name always
wins.

## D-006 — Deterministic mapping before any model

**Accepted 2026-12-13.**

Stage 1 uses autocomplete tokens, identifier aliases and label synonyms. The
mapper refuses rather than guesses. The model is stage 2 and only helps with
what remains unresolved.

**Consequences:** predictable, testable behaviour first. Some fields stay
unresolved until the model or better rules arrive. The deterministic mapper
stays as validator even after the model exists.

## D-007 — The model proposes; code applies

**Accepted 2026-12-13.**

The local model will have no tools, no page access and no ability to execute
actions. It returns structured proposals that Python validates. The human
review panel remains the final gate.

**Consequences:** more validation code and a narrower model role. Much easier
to audit and much harder to turn a prompt injection into a form submission.

## D-008 — Default deny and per-use confirmation

**Accepted 2026-12-13.**

- No page access without a user click (`activeTab`).
- High-sensitivity facts start unticked every time.
- Passwords, payment data, identity numbers, consent and checkboxes are never
  filled.
- No form submission code path.
- File uploads are unsupported in stage 1.

**Consequences:** slightly more manual work for the user, by design. A future
submission feature would require an explicit opt-in, a screenshot and a second
confirmation.

## D-009 — Loopback-only daemon with token and Origin checks

**Accepted 2026-12-13.**

Bind `127.0.0.1`, require a random token as the first WebSocket message, allow
only extension origins, and reject non-loopback Host headers. Use plain `ws://`
because traffic never leaves the machine.

**Consequences:** no TLS/certificate handling. A local process with access to
the user account can still read the token and profile; micro pen does not
defend against a compromised OS.

## D-010 — Audit redaction for high-sensitivity values

**Accepted 2026-12-13.**

Store high-sensitivity values as `null` with a redaction flag; still show them
in the review panel. Low/medium values may be stored to explain what was filled.

**Consequences:** the audit is useful without becoming a second copy of the most
sensitive facts. Screenshots can still contain those facts and must be handled
as sensitive.

## D-011 — Port range and runtime file

**Accepted 2026-12-13.**

Prefer 8765, try up to 8784, and write the chosen port, pid and token to
`runtime.json` with mode `0600` on POSIX. The panel defaults to 8765 and lets
the user change it.

**Consequences:** multiple local services can coexist. The user must update the
panel port if the daemon had to move. Auto-discovery is a possible later
improvement.

## D-012 — On-demand reader injection

**Accepted 2026-12-13.**

The page reader is an unlisted WXT script injected with `scripting.executeScript`
when the user clicks **Fill this page**. It is not a manifest content script
with broad host permissions.

**Consequences:** no background access to every page. The extension needs
`activeTab` and `scripting`, and the user must click the toolbar icon on the
tab they want to fill.

## D-013 — No PyTorch, no Electron, CPU-first

**Accepted 2026-12-13.**

The daemon is Python + FastAPI. The UI is the browser's own side panel. Model
inference will use a local runtime over HTTP (Ollama/LM Studio/llama.cpp), not a
bundled PyTorch stack.

**Consequences:** small install, works on CPU, easy model swapping. It depends
on the user installing or downloading a model runtime later. The 4 GB GPU is a
bonus, not a requirement.

## D-014 — Chrome and Firefox only

**Accepted 2026-12-13.**

Safari and mobile browsers are out of scope for now.

**Consequences:** one shared extension codebase and a manageable test matrix.
Safari may require a separate wrapper and signing process later.

## D-015 — Data folders via platformdirs

**Accepted 2026-12-13.**

Use `platformdirs.user_data_dir("micro-pen")` and allow
`MICRO_PEN_DATA_DIR` as an override for tests and advanced users.

**Consequences:** native paths on Linux, macOS and Windows; tests are isolated.
Windows ACLs, not POSIX `chmod`, protect the folder there.

## D-016 — Documentation and meta are part of the deliverable

**Accepted 2026-12-13.**

Every stage updates `README.md`, `docs/` and `micro_pen_meta/`. Meta files are
tracked; runtime data is not.

**Consequences:** a little overhead per stage, but a new session or reviewer can
resume without reconstructing context.

## D-017 — MIT licence

**Accepted 2026-12-13.**

The GitHub repository was created with an MIT `LICENSE` (copyright 2026
nomadka). `daemon/pyproject.toml` declares MIT to match.

**Consequences:** the code can be reused and modified with attribution. Model
files and third-party assets keep their own licences, which are recorded with
the stage-2 benchmark. Changing the licence later means changing both the root
`LICENSE` and the package metadata.

## D-018 — Checkbox handling: only payment checkboxes refused

**Accepted 2026-12-13.**

Only payment-related checkboxes are refused by the mapper. Other checkboxes
(e.g., newsletter opt-in, feature toggles, terms acceptance that is not
payment-related) are handled by micro pen: the deterministic mapper or model
proposes a value (checked/unchecked) based on profile preferences, and the
user reviews it in the panel.

**Consequences:** reduces manual work for common checkboxes while keeping
payment consent human-controlled. Profile needs a way to express checkbox
preferences (e.g., `preferences.newsletter: false`).

## D-019 — Opt-in cloud runtimes with explicit warnings

**Accepted 2026-12-13.**

Users may configure a cloud LLM endpoint (OpenAI-compatible API) as an
alternative runtime. Every connection attempt shows a clear warning:
"This will send your request to a remote server. High-sensitivity data may
leave your machine. Continue?" Local runtime is always preferred and default.
Cloud runtimes are never auto-selected.

**Consequences:** adds network capability but keeps it opt-in and transparent.
Profile facts are still only sent for unresolved fields (minimal context).
Audit log records cloud vs local usage.

## D-020 — VRAM-first with CPU fallback; device visibility

**Accepted 2026-12-13.**

The model runtime adapter tries to load the model on VRAM (GPU) first. If
out of memory or no GPU, it falls back to CPU. The UI and CLI always show
where the model is currently running (e.g., "Qwen3-4B on VRAM (3.2 GB)" or
"Gemma 3 4B on CPU"). User can force CPU mode.

**Consequences:** best performance by default, graceful degradation, no silent
CPU fallback that surprises the user.

## D-021 — File upload: agent proposes document from allowed folders

**Accepted 2026-12-13.**

For file upload fields, the agent searches allowed document folders for a
matching file (by name, type, profile reference). If one strong match exists,
it proposes that file for upload. If multiple or none, it prompts the user
to choose. The user must confirm every upload.

**Consequences:** reduces manual file picking for common cases (CV, ID scan)
while keeping user control. No silent uploads.

## D-022 — Full CLI interface

**Accepted 2026-12-13.**

All daemon features (profile CRUD, fill planning, model management, document
grants, chat, benchmark) are accessible via `micro-pen` CLI. Programmers can
script form fills, test mappings, and manage models without the browser.

**Consequences:** CLI becomes a first-class client alongside the extension.
Shared internal API between CLI and WebSocket handlers.

## D-023 — Model management inside micro pen

**Accepted 2026-12-13.**

Models are downloaded, listed, and switched via micro pen (CLI and panel).
Weights stored under the micro pen data directory (e.g., `models/`). No
external provider UIs (Ollama web UI, LM Studio app) required. Micro pen
handles GGUF/HF downloads, quantization selection, and model registry.

**Consequences:** self-contained model management. Adds download/verify logic
and disk usage tracking. User can have multiple models for different purposes
(speed vs accuracy, multilingual vs code).

## D-024 — Flexible date format handling with user confirmation

**Accepted 2026-12-13.**

Websites use diverse date formats (MM/DD/YYYY, DD/MM/YYYY, YYYY-MM-DD, DD.MM.YYYY, etc.). The mapper handles this by:

1. **Profile stores dates in ISO format** (YYYY-MM-DD) as the canonical representation.
2. **On fill**, the mapper detects the target field's expected format:
   - HTML5 `type="date"` → always ISO (YYYY-MM-DD) — browser handles localization
   - Text input with `placeholder` (e.g., "MM/DD/YYYY") → parse placeholder, format accordingly
   - `pattern` attribute → infer format from regex
   - Locale-aware default (from profile locale) for ambiguous cases
3. **User confirmation** when format is inferred from placeholder/pattern:
   - Show preview: "Date of birth → 04/12/1990 (MM/DD/YYYY from placeholder)"
   - User can approve or override in review panel
4. **Model assistance**: If format ambiguous, model can propose with reasoning.

**Consequences:** Correct date formatting per-site, no silent wrong-format fills, user stays in control.

## D-025 — Optional fields and completion tracking

**Accepted 2026-12-13.**

Not all form fields must be filled. The mapper distinguishes:

1. **Required fields** (HTML `required` attribute, or critical profile fields like name/email):
   - If no profile value → unresolved with reason "Required but no profile data"
   - User must provide or explicitly skip

2. **Optional fields** (no `required`, or marked optional):
   - If no profile value → omitted from proposals, tracked as "skipped optional"
   - Not shown as errors; user sees completion percentage

3. **Completion percentage** in panel UI:
   - Formula: `filled_required / total_required * 100%` + `filled_optional / total_optional`
   - Visual progress bar in review panel
   - Warning badge if required fields incomplete: "⚠ 2 required fields need your input"

**Consequences:** Users don't feel pressured to fill optional fields; clear signal on what's mandatory; progress UI guides completion.

## Open decisions
