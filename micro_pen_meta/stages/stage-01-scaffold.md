# Stage 1 — foundation

**Status:** complete
**Started:** 2026-12-13
**Completed:** 2026-12-13

## Objective

Build a usable local-first foundation: profile parsing, deterministic field
mapping, a browser side panel with review, daemon↔extension wiring, screenshot
and audit records, cross-platform paths, tests and documentation.

Stage 1 deliberately excludes the language model and document reading.

## Scope delivered

### Daemon

- `paths.py`: OS data folders via `platformdirs`, `MICRO_PEN_DATA_DIR`
  override, best-effort `0700` folder permissions on POSIX.
- `runtime.py`: one stable random token, `runtime.json` with port/pid/timestamp,
  `0600` file mode on POSIX, free-port search 8765–8784.
- `bootstrap.py`: creates `profile.md` from a bundled template or the fictional
  demo; never overwrites unless forced.
- `profile/schema.py`: `Fact`/`Profile`, full-name composition in both orders,
  explicit full-name override, "About me" extraction.
- `profile/parser.py`: strict frontmatter split, YAML safe load, fact walking,
  metadata (`source`, `confidence`, `sensitivity`, `confirm`, `inferred`),
  choice maps, document references, warnings.
- `profile/registry.py`: 23 canonical fields, synonyms, identifier aliases,
  autocomplete tokens, generic-label and blocker logic.
- `fill/formatters.py`: date parsing/formatting, ISO country lookup, email
  validation.
- `fill/choices.py`: built-in choice maps merged with profile overrides.
- `fill/mapper.py`: plan generation with refusal rules, select/radio matching,
  country/date handling, max-length guard, confidence and provenance.
- `audit.py`: SQLite sessions/events/screenshots, WAL, profile hash, high-value
  redaction, PNG magic/size checks.
- `chat.py`: deterministic help/status/profile/privacy/fill/screenshot replies.
- `server.py`: FastAPI app, Host guard, WebSocket first-message auth, Origin
  guard, messages `ping`, `profile.summary`, `plan.request`, `actions.verified`,
  `screenshot`, `chat`.
- `cli.py`: `serve`, `init`, `doctor`, `token`, `profile show`, `bench`
  placeholder, `version`.
- `data/fields.yaml`, `data/choices.yaml`, `profile_template.md`,
  `profile_demo.md`.

### Extension

- WXT 0.20 + TypeScript project targeting Chrome MV3 and Firefox MV3.
- `background.ts`: WebSocket client, first-message auth, request/response map,
  timeouts, settings, profile/chat/collect/plan/apply/screenshot handlers,
  Chrome side-panel behavior, Firefox sidebar action.
- `reader.ts`: on-demand unlisted script; visible-field snapshot; stable
  `data-micropen-*` attributes; radio grouping; native value setters;
  `input`/`change`/`blur` events; read-back verification.
- `panel/`: plain DOM/CSS side panel with status, settings, chat, fill button,
  review card, sensitivity badges, unresolved reasons, apply status,
  screenshot feedback.
- `lib/protocol.ts`: shared TypeScript wire types.
- Icons generated with a small Python PNG writer (no Pillow dependency).

### Docs and meta

- Root `README.md` with quick start and status.
- `docs/index.md`, `install.md`, `use.md`, `profile.md`, `privacy.md`,
  `how-it-works.md`, `develop.md`, `roadmap.md`.
- `FEATURES.md`.
- `daemon/README.md`, `extension/README.md`.
- This meta directory.

## Security properties

- Daemon binds `127.0.0.1` only.
- Host header must be `127.0.0.1`, `localhost` or `testserver`.
- WebSocket Origin must be `chrome-extension://` or `moz-extension://` (native
  test clients may omit it).
- First WebSocket message must be a valid `auth` token, compared with
  `secrets.compare_digest`.
- No page access until the user clicks the toolbar icon; reader is injected
  on demand with activeTab + scripting.
- High-sensitivity facts and `confirm: each_use` facts start unticked.
- Passwords, payment data, identity numbers, consent, checkboxes and file
  uploads are refused by the mapper.
- No submit action or submit code path.
- Audit log redacts high-sensitivity values.
- Screenshots validated as PNG, capped at 20 MB, hashed.

## Verification

### Python tests

Command:

```bash
cd /home/nomad/codebase/projects/micro_pen/daemon
/home/nomad/codebase/projects/micro_pen/micro_pen/bin/python -m pytest -q
```

Result: **39 passed**, 1 third-party Starlette/httpx deprecation warning.

Coverage areas:

- `test_profile.py` — frontmatter, facts, dates, names, errors, warnings.
- `test_registry.py` — labels, blockers, autocomplete, identifiers.
- `test_formatters.py` — dates, countries, email.
- `test_mapper.py` — common fields, full name, gender, country, DOB,
  refusals, long values, sex-at-birth, about.
- `test_bootstrap.py` — template, demo, no overwrite.
- `test_runtime.py` — token stability, env override, runtime file.
- `test_server.py` — health, host guard, WS auth, plan, verify, screenshot,
  chat, bad token, bad origin, bad host.

### Daemon WebSocket E2E

`scripts/smoke.py` starts a real daemon with a temporary demo profile, connects
with a real token and extension Origin, then checks:

- health returns 21 facts and no profile values;
- auth/hello and ping/pong;
- profile summary returns Jane Ann Doe;
- plan proposes first/last/email/DOB, leaves terms/CV unresolved;
- verification is recorded;
- screenshot is stored (69-byte test PNG);
- chat returns the status text.

Result: `SMOKE OK`.

### Extension builds and lint

| Check | Result |
| --- | --- |
| `npm run compile` | pass |
| Chrome build | 31.98 kB |
| Firefox build | 32.14 kB |
| `web-ext lint` | 0 errors, 1 Android min-version warning |

### Chrome extension E2E

`python scripts/smoke.py --chrome` loaded `.output/chrome-mv3` in headless
Chromium and started the service worker. Through the panel page, it sent
`settings.set`, `connect`, `profile` and `chat` messages to the background
worker and then to the real daemon.

Result:

- service worker loaded;
- manifest version 0.1.0;
- setting saved;
- connection status `ready`;
- profile 21 facts, name Jane Ann Doe;
- chat reply `Status…`;
- `SMOKE OK`.

### Reader/apply E2E

`python scripts/reader_smoke.py` served a local form with text, email, tel,
date, select, radio, textarea, checkbox and file inputs. A temporary copy of the
Chrome build added a test-only host permission so the test could inject
`reader.js` directly.

Result:

- 10 fields collected with correct labels and kinds;
- select and radio options collected;
- daemon plan produced 8 proposals and 2 unresolved (consent and CV);
- all 8 proposals applied and read back as verified;
- DOM contained the expected first/last/email/phone/DOB/country/gender/about;
- consent checkbox remained unchecked;
- `READER SMOKE OK`.

Production builds do **not** include the test host permission.

### CLI smoke

`version`, `init --demo`, `profile show`, `doctor`, `token` all returned
expected output. `doctor` correctly reported no local model runtime.

## Bugs found and fixed during the stage

1. **Parser double-set** — the initial walker could set a fact twice when a
   mapping was revisited. Reworked `_walk` to set each leaf once.
2. **"Male" matched "Female"** — bidirectional substring matching in the
   dropdown matcher chose the wrong gender option. Changed to one-direction
   substring plus a two-token overlap fallback; regression tested.
3. **WXT treated `content.ts` as a manifest content script** and demanded
   `matches`. Renamed the on-demand script to `reader.ts` and updated the
   injected file path.
4. **Firefox manifest warning** — missing `data_collection_permissions`.
   Declared `required: ["none"]` and raised the desktop minimum to Firefox 140.
5. **Firefox toolbar had no action** — added an `action` manifest entry so both
   browsers have a toolbar button.
6. **No extension icon** — generated five PNG sizes with a dependency-free
   script.

## Deviations and decisions

- The local model is not wired in stage 1. The chat is deterministic; this is
  explicit in the UI and docs.
- File uploads remain unresolved by design.
- Screenshots are viewport captures (`captureVisibleTab`), not full-page.
- The panel's chat accepts commands, not editable plan values.
- Firefox Android is not supported; lint warns about its lower minimum version.
- The GitHub repository provides an MIT `LICENSE` (copyright 2026 nomadka);
  `pyproject.toml` declares MIT.
- **Stage 1 refuses all checkboxes.** Stage 2 will change this: only payment
  checkboxes refused; other checkboxes handled by micro pen (proposed from
  profile preferences, user reviews).

## Known gaps

- Windows/macOS end-to-end not run.
- Reader apply logic is exercised on a real local form by
  `scripts/reader_smoke.py`; broader site fixtures are still needed.
- No audit schema migration system yet.
- Profile warnings are shown in CLI/doctor, not prominently in the panel.
- Token lives in extension local storage, not the OS keychain.
- `doctor` probes common local model ports but there is no model integration.
- The field registry is English-centric with some European synonyms.

## How to resume

1. Read `../STATUS.md`.
2. Start the daemon with the demo profile and check the panel still connects.
3. Read `../../docs/roadmap.md` stage 2.
4. Create `stages/stage-02-model.md` before starting stage 2.
5. Record benchmark fixtures and model licences as they are decided.

## Next stage inputs

- User's remote git URL for the initial push.
- Decision on how model files are obtained (bundled, downloaded, or
  user-supplied runtime).
- Windows/macOS availability for a later test pass.
