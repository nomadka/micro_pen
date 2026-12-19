# Privacy and permissions

micro pen is built around a simple rule: your data stays on your computer, and
you approve every value before it is written to a page.

This page describes what the software actually does in stage 1. Planned
features are labelled as such.

## The short version

- The daemon listens only on `127.0.0.1` (your own machine).
- There is no account, no telemetry, no analytics and no cloud API.
- The extension connects only to the local daemon.
- Your profile is a plain local file.
- The audit log redacts high-sensitivity values.
- Passwords, payment details, consent boxes and checkboxes are never filled.
- micro pen never submits a form.
- File uploads and document reading are not implemented yet.

## Network behaviour

| Component | Connects to | Purpose |
| --- | --- | --- |
| Daemon | Nothing outbound | Waits for the local extension |
| Extension | `ws://127.0.0.1:<port>` | Sends page snapshots, receives plans |
| Panel | The extension background worker | Same-machine messaging |
| Stage 2 model | A local model runtime on `127.0.0.1` | Planned; still no cloud |

The daemon binds to the loopback interface, not to your LAN. It chooses a free
port between 8765 and 8784. The Host header must be `127.0.0.1`, `localhost` or
`testserver`; WebSocket connections must come from an extension origin
(`chrome-extension://` or `moz-extension://`) and present the pairing token.

The token is generated on first run and stored in `runtime.json` with mode
`0600` on POSIX systems. The data folder is tightened to `0700`. The token is
printed by `micro-pen serve` and `micro-pen token`; treat it like a local
password.

No certificate or TLS is used because traffic never leaves the loopback
interface. A local process that can read your user account can also read the
token and profile. micro pen does not defend against a compromised operating
system.

## Browser extension permissions

| Permission | Why it is needed |
| --- | --- |
| `storage` | Remember the token and port |
| `tabs` | Identify the active tab and capture its visible area |
| `activeTab` | Fallback temporary access to the active tab |
| `host_permissions` (`http://*/*`, `https://*/*`) | Inject the page reader and read the current page for Fill and page chat |
| `scripting` | Inject the page reader when you click **Fill** or send a page question |
| `sidePanel` (Chrome) | Show the Chrome side panel |

The extension requests host access to normal `http` and `https` pages so the
reader can run on the site you are viewing. Browser pages and internal URLs stay
off limits. The reader is still injected only on demand after you click **Fill
this page** or ask a question in the panel; it is not a declared content script.

The page reader collects:

- the page URL and title;
- a visible page text excerpt (up to about 2,000 characters) so panel chat can
  answer questions about the current page;
- visible form field labels, names, ids, placeholders, autocomplete tokens and
  input types;
- dropdown and radio options;
- current field values, so the review can account for content already on the
  page (explicit overwrite rules are a later improvement);
- nothing else from the page body.

It does not read cookies, local storage or password fields. Page text and field
values go to the local daemon (and the local model for page chat); they are not
sent to the website or to a cloud runtime unless you explicitly opt in.

The token is stored in the extension's local storage. Other extensions cannot
read it through normal extension APIs, but a compromised browser profile can.

## What is stored locally

All paths are inside the data folder shown by `micro-pen doctor`.

| File | Contents | Sensitivity |
| --- | --- | --- |
| `profile.md` | Your facts and free-text sections | High |
| `runtime.json` | Port, process id, pairing token | High |
| `audit.sqlite3` | Sessions, proposals, verification results, screenshot metadata | Medium |
| `screenshots/*.png` | Visible tab after applying a plan | High |
| `logs/` | Reserved for daemon logs | Low |

Audit records include the page origin, URL, title, field keys, sensitivity
level, the source of each proposal and whether verification succeeded. For
**high-sensitivity** fields and any fact marked `confirm: each_use`, the value
is stored as `null` with `"redacted": true`. Other low- and medium-sensitivity
values may be stored so you can review what was filled.

Screenshots are not encrypted. They can contain any visible personal data on
the page, including data entered by the site itself. Delete old screenshots if
you do not need them.

The profile, database and screenshots are not encrypted by micro pen. Use:

- full-disk encryption;
- a password-protected OS account;
- a screen lock;
- normal file backups stored somewhere safe.

## What micro pen refuses to do

These are enforced in code, not just in the prompt:

- **No form submission.** There is no submit action in the extension or daemon.
- **No password fields.** Inputs of type `password` are skipped.
- **No payment data.** Labels mentioning cards, CVV, IBAN, account numbers,
  sort codes and similar are blocked.
- **No identity numbers.** Passport, driving licence, SSN, tax id and similar
  labels are blocked.
- **No consent.** Consent controls, terms checkboxes and "I agree" controls are
  left to you.
- **No checkboxes at all.** Even harmless-looking checkboxes need a human
  decision.
- **No file uploads.** Uploads are deliberately unsupported in stage 1.
- **No guessing a dropdown option.** If no truthful option exists, the field is
  reported as unresolved.
- **No auto-retry with invented data.** A failed verification is reported, not
  papered over.

A human must review the plan and click **Apply**. A human must submit the form.

## High-sensitivity confirmation

Facts marked high, either by the field registry or by your profile, produce a
proposal with `requires_confirmation: true`. The review panel:

1. leaves the row unticked;
2. shows a **high** and **confirm** badge;
3. applies the value only if you tick that row and click **Apply**.

`confirm: each_use` in the profile has the same effect. The confirmation is per
fill, not remembered for next time.

## The future local model

Stage 2 will run a local, lightweight language model to help with unfamiliar
field labels. The design constraints are:

- model weights and inference stay on your computer;
- no cloud fallback;
- the model proposes values or mappings, but cannot execute actions;
- deterministic code validates and applies every proposal;
- the review panel remains the final gate;
- high-sensitivity rules remain unchanged.

Document reading will require an explicit folder allowlist. Source folders will
be read-only. None of that is active in stage 1.

## Deleting your data

1. Stop `micro-pen serve` with `Ctrl+C`.
2. Delete the data folder shown by `micro-pen doctor`.
3. Remove the extension or clear its storage if you also want to remove the
   saved token.

There is no remote copy to delete. If you made backups, delete those too.

## Reporting a privacy problem

Do not include your profile, token, screenshots or audit database in a public
issue. Describe the behaviour and, if needed, share a redacted example.

Next: [how it works](how-it-works.md).
