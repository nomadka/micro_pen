# Features and limits

A one-page checklist of what micro pen does today (stage 1) and what is
planned. For how to use a feature, follow the links in
[docs/index.md](docs/index.md).

## Working today

| Feature | Notes |
| --- | --- |
| Local daemon | FastAPI/uvicorn on `127.0.0.1`, port 8765 or the next free one |
| Pairing token | Random token, `runtime.json` mode `0600` on POSIX |
| Origin and Host checks | Extension origins only; loopback Host names only |
| Markdown profile | YAML frontmatter plus a Markdown body |
| Separate names | Given, middle, family, suffix, preferred; full-name composition |
| Name order | `given-family` or `family-given` |
| Gender | Canonical values plus per-profile choice maps |
| Survival | Date of birth, sex at birth and identity fields are high sensitivity |
| Facts with provenance | `source`, `confidence`, `sensitivity`, `confirm` |
| Profile warnings | Invalid sensitivity/confirm values are reported, not hidden |
| Profile reload | Re-read before each fill when the file changes |
| Field registry | 23 common identity, contact, address, work and about fields |
| Autocomplete matching | Standard HTML `autocomplete` tokens |
| Identifier matching | `firstName`, `postal_code`, `shipping_country`, etc. |
| Label synonyms | English plus some German/French/Spanish/Italian/Portuguese/Dutch |
| Dropdown matching | Real option values and labels; no positional guessing |
| Radio groups | Synthetic group IDs; option labels matched truthfully |
| Country handling | ISO alpha-2/alpha-3/name lookup with `pycountry` |
| Date formatting | ISO for date inputs; locale-aware for text inputs |
| Email validation | Obvious malformed addresses are refused |
| Max-length guard | Values that do not fit are left unresolved |
| Refusal rules | Passwords, payment data, identity numbers, consent, checkboxes |
| File upload refusal | Reported as unsupported |
| Fill plan | Proposals, sources, confidence, sensitivity and unresolved reasons |
| Review UI | Tick/untick each value; high-sensitivity rows start unticked |
| Apply and verify | Native value setters, input/change events, read-back checks |
| Screenshot | Captured after apply; PNG validated, hashed and stored |
| Audit log | SQLite sessions/events/screenshots; high values redacted |
| Chrome side panel | Built with WXT; toolbar action opens the panel |
| Firefox sidebar | Built from the same source; toolbar action opens it |
| Chat | Deterministic help/status/profile/privacy/fill/screenshot replies |
| Cross-platform paths | Linux, macOS and Windows data folders via `platformdirs` |
| Docs and meta | User docs, developer docs, stage status and session log |
| Tests | 39 pytest tests; daemon, Chrome and reader smoke scripts |
| No cloud | No account, telemetry, remote fonts, CDNs or cloud APIs |

## Deliberately not automatic

| Action | Behaviour |
| --- | --- |
| Form submission | No submit code path exists |
| Checkboxes | Always left to the human |
| Consent controls | Always left to the human |
| Passwords | Skipped |
| Card/payment fields | Blocked |
| Government/identity numbers | Blocked |
| File uploads | Not implemented |
| Unknown fields | Reported as unresolved |

## Stage 2

- Local model runtime adapter (Ollama, LM Studio, llama.cpp).
- Benchmark of Qwen3-4B, Gemma 3 4B and Granite 4.0 Micro.
- Model-assisted mapping for unresolved fields, with JSON-schema output.
- Local chat with the model.
- Folder allowlist and read-only document reading.
- Model download/selection UX and a CPU fallback.

## Stage 3 and later

- File uploads with a per-file chooser.
- Multi-page forms.
- Editable review values.
- Opt-in local site memory.
- Document citations at page/paragraph level.
- Signed browser packages and installers.
- Windows/macOS test matrix, translations, accessibility, optional encrypted
  storage.

## Limits

- English-centric field synonyms; coverage is not universal.
- No per-site memory in stage 1.
- No multi-page form handling yet.
- No document reading yet.
- No model in stage 1.
- Chrome and Firefox only; Safari deferred.
- Browser internal pages (`chrome://`, `about:`) are off limits.
- Firefox add-on is temporary until a signed package exists.
- The daemon and extension are versioned together; no compatibility promise
  between mixed versions yet.
- Linux is the only platform exercised end-to-end on this machine.

See [docs/roadmap.md](docs/roadmap.md) for acceptance criteria.
