# micro pen documentation

micro pen fills online forms from a profile stored on your own computer. You
review every value before it touches the page, and you submit the form yourself.
Nothing is sent to a cloud service.

This page is the map. You do not need to read everything.

## New here?

1. [Install micro pen](install.md) — set up the daemon and the browser
   extension.
2. [Everyday use](use.md) — fill your first form.
3. [Privacy and permissions](privacy.md) — understand what the extension can
   see and what micro pen refuses to do.

## Understand your data

- [Profile format](profile.md) — how to write and maintain `profile.md`.
- [How it works](how-it-works.md) — the moving parts in plain language.

## Build or change it

- [Development](develop.md) — repository layout, tests, extension builds.
- [Roadmap](roadmap.md) — what stage 2 and later will add.
- [Features and limits](../FEATURES.md) — a one-page checklist.

## What works today

Stage 1 provides:

- a local daemon on `127.0.0.1` with a pairing token;
- a Markdown profile with separate first, middle and last names;
- deterministic matching of common identity, contact, address and work fields;
- choice and country handling, including real dropdown options;
- a review panel in Chrome's side panel and Firefox's sidebar;
- deterministic chat commands in the panel;
- screenshot capture after applying a plan;
- a local SQLite audit log that redacts high-sensitivity values;
- cross-platform data locations and no PyTorch, Electron or cloud calls.

Stage 2 adds the local language model, document reading from folders you allow,
and the benchmark that chooses the default model. See the
[roadmap](roadmap.md).

## Quick commands

```bash
micro-pen init                 # create profile.md from the template
micro-pen init --demo --force  # replace it with fictional demo data
micro-pen serve                # start the local daemon
micro-pen doctor               # check paths, profile and local model runtimes
micro-pen profile show         # print a profile summary
micro-pen token                # print the pairing token
micro-pen version
```

Run `micro-pen --help` for the full command list.

## A note on names

The core profile stores `given`, `middle` and `family` separately. micro pen
composes a full name when a form asks for one, and follows the `order` setting
for cultures that write the family name first. See
[profile format](profile.md#names).
