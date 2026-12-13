# micro pen daemon

The local-only brain of micro pen. It reads your profile, turns a page snapshot
into a deterministic fill plan, stores a local audit log and screenshots, and
serves the browser extension over a loopback WebSocket.

It listens only on `127.0.0.1` and requires a pairing token. It never submits
forms and has no cloud calls.

## Why it exists

The browser cannot safely read arbitrary local files, so a small local process
owns the profile and the security rules. The extension is a thin client: it
collects field metadata only after you click **Fill this page**, shows the plan
for review, and applies only what you approve.

## Run

From the repository root with the environment active:

```bash
micro-pen init
micro-pen serve
```

Or with the existing development environment:

```bash
micro_pen/bin/micro-pen init --demo
micro_pen/bin/micro-pen serve
```

Useful commands:

```bash
micro-pen doctor
micro-pen profile show
micro-pen profile show --reveal
micro-pen token
micro-pen version
```

## Tests

```bash
cd daemon
pytest -q
```

The suite covers the profile parser, field registry, mapper, formatters, audit
log, HTTP host guard and WebSocket auth/plan/verify/screenshot/chat flows.

## Data

The daemon uses the OS application data folder (`platformdirs`) and stores:

- `profile.md` — facts and free-text sections;
- `audit.sqlite3` — sessions, events and screenshot metadata;
- `screenshots/` — PNGs captured after a fill;
- `runtime.json` — port, pid and pairing token.

Set `MICRO_PEN_DATA_DIR` to override the folder. Set `MICRO_PEN_TOKEN` for
tests or a fixed local token.

## Protocol

The extension authenticates with a first WebSocket message
`{"type":"auth","token":"..."}`. Requests carry an `id`; responses echo it.
See `src/micropen/protocol.py` and `../extension/lib/protocol.ts`.

## Status

Stage 1 is complete: deterministic mapping, review, apply, screenshot and audit.
Stage 2 adds a local language model and document access. See the repository
root `README.md`, `docs/` and `micro_pen_meta/` for the full story.
