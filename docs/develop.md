# Development

This page is for changing micro pen. If you only want to use it, read
[install](install.md) and [everyday use](use.md).

## Repository layout

```text
micro_pen/
├── daemon/                     Python package and tests
│   ├── pyproject.toml
│   ├── README.md
│   ├── src/micropen/
│   │   ├── __init__.py          version
│   │   ├── __main__.py          python -m micropen
│   │   ├── cli.py               micro-pen command
│   │   ├── server.py            FastAPI app and WebSocket
│   │   ├── protocol.py          wire models
│   │   ├── runtime.py           token, port, runtime.json
│   │   ├── bootstrap.py         first-run profile
│   │   ├── paths.py             cross-platform data folders
│   │   ├── audit.py             SQLite audit log and screenshots
│   │   ├── chat.py              deterministic chat replies
│   │   ├── profile/
│   │   │   ├── schema.py        Fact and Profile
│   │   │   ├── parser.py        YAML frontmatter + Markdown
│   │   │   └── registry.py      field registry and matching
│   │   ├── fill/
│   │   │   ├── mapper.py        plan generation
│   │   │   ├── choices.py       choice map merging
│   │   │   └── formatters.py    dates, countries, email
│   │   └── data/
│   │       ├── fields.yaml      canonical fields and synonyms
│   │       ├── choices.yaml     default gender/yes-no maps
│   │       ├── profile_template.md
│   │       └── profile_demo.md
│   └── tests/                   pytest suite
├── extension/                  WXT + TypeScript browser extension
│   ├── package.json
│   ├── wxt.config.ts
│   ├── entrypoints/
│   │   ├── background.ts        WebSocket client, tab coordination
│   │   ├── reader.ts            injected page reader/applier
│   │   └── panel/               side panel UI (HTML/CSS/TS)
│   ├── lib/protocol.ts         shared wire types
│   └── public/icon/            generated icons
├── docs/                       user and developer documentation
├── scripts/smoke.py            daemon + Chrome smoke test
├── scripts/reader_smoke.py     injected reader/apply test on a local form
├── micro_pen_meta/             stage status, decisions, session log
├── micro_pen/                  existing development virtualenv
├── LICENSE                     MIT licence
└── README.md
```

The root `LICENSE` is MIT. `daemon/pyproject.toml` declares the same licence.

## Environment

Use the existing environment on this machine:

```bash
source micro_pen/bin/activate
```

For a fresh clone, follow [install](install.md). The daemon is an editable
install, so source changes take effect without reinstalling. The extension is
built with WXT:

```bash
cd extension
npm install
```

Node 20+ is required. The current lockfile was created with Node 22 and WXT
0.20.

## Daemon commands

From the repository root, with the environment active:

```bash
micro-pen version
micro-pen doctor
micro-pen init --demo --force
micro-pen profile show
micro-pen serve --port 8765
pytest -q
```

With the existing environment and no activation:

```bash
micro_pen/bin/micro-pen doctor
micro_pen/bin/python -m pytest -q
```

Run pytest from `daemon/` or pass `daemon/tests`. The `testpaths` setting
expects the `daemon` directory as the working directory.

The test suite covers:

- profile parsing, metadata and full-name composition;
- field registry matching, autocomplete tokens and identifier aliases;
- date, country and email formatting;
- mapper behaviour for selects, radios, dates, consent, checkboxes and limits;
- bootstrap templates and token/runtime handling;
- HTTP host guard, WebSocket auth, plan/verify/screenshot/chat flows;
- audit redaction and screenshot validation (through the server test).

## Extension commands

```bash
cd extension
npm run compile        # wxt prepare + tsc --noEmit
npm run build          # Chrome MV3 → .output/chrome-mv3
npm run build:firefox  # Firefox MV3 → .output/firefox-mv3
npm run zip            # Chrome zip (release helper)
npm run zip:firefox    # Firefox zip (release helper)
```

Validate the Firefox build with Mozilla's linter:

```bash
npx --yes web-ext lint --source-dir .output/firefox-mv3 --output text
```

The current build has zero lint errors and one warning about Firefox for
Android's minimum version. Desktop Firefox is the target.

### Smoke tests

`scripts/smoke.py` starts a real daemon with a temporary demo profile, exercises
the WebSocket protocol, and cleans up:

```bash
python scripts/smoke.py
python scripts/smoke.py --chrome   # also load the Chrome build
python scripts/reader_smoke.py     # local form + real reader apply
```

The `--chrome` check needs a built `.output/chrome-mv3` and a Chromium/Chrome
binary. It launches headless with a temporary profile, finds the service
worker, opens the panel page and sends real extension messages to the daemon.
Set `CHROMIUM=/path/to/binary` if the browser is not on `PATH`. Firefox has no
equivalent CDP check; use `web-ext lint` plus a manual load.

`reader_smoke.py` goes further: it serves a local form, makes a temporary copy
of the Chrome build with a test-only `http://127.0.0.1/*` host permission,
injects `reader.js`, gets a real plan from the daemon, applies it, and checks
the DOM values. Production builds keep `activeTab`-only access.

### How the extension fits together

- `entrypoints/background.ts` owns the WebSocket client and the request map. It
  loads the token/port from `browser.storage.local`, authenticates with a first
  `auth` message, and exposes message kinds to the panel.
- `entrypoints/reader.ts` is an **unlisted script**, not a manifest content
  script. The background injects it with `browser.scripting.executeScript` only
  after the user clicks **Fill this page**. That keeps the extension out of
  pages until asked.
- `entrypoints/panel/main.ts` is plain TypeScript and DOM APIs. There is no UI
  framework and no build-time CSS pipeline beyond WXT/Vite.
- `lib/protocol.ts` mirrors `daemon/src/micropen/protocol.py`. Update both when
  the wire format changes.

The panel calls the background, the background calls the daemon, and the
background calls the reader in the active tab. The reader never talks to the
daemon directly.

### Trying the extension by hand

1. Build both targets.
2. Start the daemon with the demo profile.
3. Load the unpacked extension.
4. Connect with the printed token and port.
5. Open a local test form with a few labelled inputs.
6. Click **Fill this page**, review, apply, check the screenshot.

For Chrome service-worker debugging, open `chrome://extensions`, find micro
pen, and click the **service worker** link. For the panel, right-click inside
it and choose **Inspect**. Firefox equivalents are under
`about:debugging#/runtime/this-firefox`.

## Adding a field

1. Add an entry to `daemon/src/micropen/data/fields.yaml` with a stable `key`,
   label, type, sensitivity and synonyms.
2. Add identifier aliases in `profile/registry.py` if sites use names such as
   `firstName` or `postal_code`.
3. Add a choice map in `data/choices.yaml` if the field is a choice.
4. Add mapper tests for the label and for a realistic page snapshot.
5. Update `profile_template.md` if users should see the fact in a new profile.
6. Update docs if the field has special behaviour.

Keep synonym matching conservative. A missed field is a small inconvenience; a
wrong value in a legal name or date of birth is a real problem.

## Changing the wire protocol

1. Change the Pydantic model in `daemon/src/micropen/protocol.py`.
2. Change the matching type in `extension/lib/protocol.ts`.
3. Update the handler in `daemon/src/micropen/server.py`.
4. Update `background.ts` and the panel/reader consumer.
5. Increase `PROTOCOL_VERSION` only for breaking changes.
6. Add or update tests on both sides.
7. Run `npm run compile`, both builds, and pytest.

The extension and daemon are versioned together in stage 1. There is no
backward-compatibility promise yet.

## Adding the local model (stage 2)

The planned shape:

- a `model/` package in the daemon that talks to a local runtime over
  `127.0.0.1` (Ollama, LM Studio or llama.cpp server);
- a prompt that receives field metadata and only the minimum profile context;
- a JSON-schema-constrained response of proposed mappings/values;
- deterministic validation, then the existing review gate;
- a benchmark harness comparing the candidate models on CPU and GPU;
- no tools, no page access, no submission, no cloud fallback.

Do not let the model mutate the profile or execute actions. Keep the
deterministic mapper as the first pass and as the final validator.

## Before committing

- `pytest -q` passes.
- `npm run compile` passes.
- Both extension targets build.
- Firefox lint has no errors.
- The demo profile still parses.
- A manual fill on a local test page works.
- No real profile, token, screenshot or audit database is staged.
- `micro_pen_meta/STATUS.md` and the current stage file are updated.

## Where to record status

`micro_pen_meta/` is the project memory:

- `STATUS.md` — current stage, verification results, next action;
- `ROADMAP.md` — stages and acceptance criteria;
- `DECISIONS.md` — durable architecture decisions;
- `TODO.md` — prioritised open work;
- `stages/` — one detailed file per stage;
- `sessions/` — chronological work log.

Update it when a stage changes, not only when code changes. The next session
should be able to resume from those files alone.

## Style

- Python: standard library + typed dataclasses/Pydantic, small modules, no
  clever metaprogramming. Comments explain safety decisions.
- TypeScript: strict mode, plain DOM, no framework, no remote assets.
- Docs: plain Markdown, short sections, examples that can be copied.
- Errors: say what happened and what the user can do next, without leaking
  sensitive values.

Next: [roadmap](roadmap.md).
