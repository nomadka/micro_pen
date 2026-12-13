# How it works

This page explains the moving parts without requiring you to read the code.

## The big picture

```text
┌────────────────────────── browser ──────────────────────────┐
│  side panel / sidebar          page reader (injected)       │
│  review + chat + settings      reads labels and field types │
│            │                            │                   │
│            └──── extension background worker ───┘           │
│                         │                                   │
└─────────────────────────┼───────────────────────────────────┘
                          │ WebSocket on 127.0.0.1
                          ▼
┌────────────────────── local daemon ─────────────────────────┐
│  token check → profile parser → deterministic mapper        │
│                    │                                        │
│                    ├── fill plan (proposals + unresolved)   │
│                    ├── SQLite audit log                     │
│                    └── screenshots on disk                  │
└─────────────────────────────────────────────────────────────┘
```

There are four pieces:

1. **Side panel / sidebar.** The visible UI. It shows the plan, lets you tick
   values, and sends chat commands.
2. **Background worker.** A small extension process that owns the WebSocket to
   the daemon, remembers the token and port, and coordinates the page reader.
3. **Page reader.** A script injected into the current tab only after you click
   **Fill this page**. It collects field metadata and applies approved actions.
4. **Daemon.** A Python FastAPI/uvicorn process bound to `127.0.0.1`. It reads
   the profile, builds the plan and records the result.

There is no cloud component. The stage-1 chat is deterministic and runs in the
daemon; it does not call a model.

## What happens during a fill

1. You click **Fill this page**.
2. The background worker injects `reader.js` into the active tab if needed.
3. The reader collects a snapshot: URL, title and visible fields.
4. The background worker sends the snapshot over the authenticated WebSocket.
5. The daemon reloads `profile.md` if it changed.
6. The mapper produces a `FillPlan`:
   - `proposals` — fields it can fill, with values and explanations;
   - `unresolved` — fields it will not fill, with reasons.
7. The daemon creates an audit session and records the plan.
8. The panel renders a review card. High-sensitivity rows are unticked.
9. You tick or untick rows and click **Apply**.
10. The background worker sends only the chosen actions to the page reader.
11. The reader writes values, dispatches `input`/`change` events, and reads the
    fields back.
12. The results go back to the daemon and are recorded.
13. The panel asks the background worker to capture the visible tab and send a
    PNG to the daemon.
14. The daemon validates the PNG, stores it under `screenshots/`, and records
    its hash and size.

At no point does the daemon or the extension press a submit button.

## How fields are matched

The mapper is deliberately deterministic in stage 1. It tries these signals,
strongest first:

1. **HTML autocomplete tokens.** `given-name`, `email`, `address-line1`,
   `country` and similar standard tokens.
2. **Field name and id aliases.** For example `firstName`, `postal_code` and
   `shipping_country`.
3. **Label synonyms.** A registry of English and some European synonyms, such
   as "Surname", "Postcode", "Mobile number" and "Date of Birth".
4. **Placeholder or identifier text.** Used only when the earlier signals did
   not match.

The field registry is in
`daemon/src/micropen/data/fields.yaml`. It also declares each field's type and
default sensitivity. Keeping this file boring and reviewable is intentional.

Matching is conservative:

- "Company name" maps to your employer, not your own name.
- "Emergency contact first name" and "Reference email" are not treated as your
  own details.
- "Job title" maps to your job title; a bare "Title" maps to an honorific.
- A generic "Name" maps to your full name only when nothing more specific is
  present.
- A country is matched against the real option labels, never by position.

If a section header is ambiguous, the mapper prefers leaving the field
unresolved over filling the wrong thing.

## Values and formatting

- Separate name parts are composed into a full name, respecting `order`.
- Dates are normalised for `date` inputs and localised for text inputs.
- Countries are looked up with `pycountry` and matched against real options.
- Choice maps translate canonical values such as `female` to labels such as
  `Female`, `Woman` or `F`.
- Email addresses are checked for an obvious `name@host.tld` shape.
- A value longer than `maxlength` is left unresolved rather than truncated.

## The review gate

The daemon never receives an instruction to "just fill it". It builds a plan.
The extension applies only the rows you selected, and only after you click
**Apply**.

The panel marks:

- **medium** sensitivity with an amber badge;
- **high** sensitivity and `confirm: each_use` with a red **confirm** badge and
  an initially unticked row;
- unresolved fields with a reason.

The audit log redacts high-sensitivity values, but the panel must show them so
you can review them. That is why the panel itself is sensitive.

## Wire protocol

The daemon and extension speak JSON over one WebSocket, `/ws`. The first
message must be:

```json
{"type": "auth", "token": "..."}
```

After that, requests carry an `id` and a `payload`. Responses echo the `id`.

| Request | Response | Purpose |
| --- | --- | --- |
| `ping` | `pong` | Check the connection |
| `profile.summary` | `profile.summary` | Profile path, counts, name, email |
| `plan.request` | `plan.proposed` | Build and record a fill plan |
| `actions.verified` | `actions.verified` | Record read-back results |
| `screenshot` | `screenshot.saved` | Validate and store a PNG |
| `chat` | `chat.reply` | Deterministic assistant reply |

The first successful connection also receives a `hello` message with the
protocol version. The Python models live in
`daemon/src/micropen/protocol.py`; the TypeScript types live in
`extension/lib/protocol.ts`.

## Audit log

The SQLite database has three tables:

- `sessions` — page origin, URL, title, profile schema/hash, status;
- `events` — proposals, unresolved fields, verification results;
- `screenshots` — path, SHA-256 and byte size.

It is append-oriented and local. It is not a backup of your profile and it is
not a browsing history: only pages you explicitly fill are recorded.

## Why not let the model act directly?

Because form filling is a security-sensitive action. A model that can click,
submit or invent values is hard to audit. In stage 1 the model is absent
entirely. In stage 2 it will only propose values for fields the deterministic
mapper could not resolve; deterministic code and the review panel stay in
control.

## Cross-platform choices

- Python `platformdirs` chooses the OS data folder.
- Paths use `pathlib`, not hard-coded separators.
- The daemon binds IPv4 loopback.
- The extension is built from the same TypeScript source for Chrome and
  Firefox, with browser-specific manifest entries.
- The only platform-specific file-permission call is a best-effort POSIX
  `chmod`; Windows relies on the user profile's ACLs.

## Limits of stage 1

- English-centric field synonyms, with some European coverage.
- No site-specific memory; every fill re-reads the page.
- No file uploads or document reading.
- No model, embeddings or free-form chat.
- No automatic submission by design.
- Chrome and Firefox only; Safari is out of scope for now.

Next: [development](develop.md) or [roadmap](roadmap.md).
