# micro pen meta

This folder is the project's working memory. It is not part of the shipped app
and it contains no secrets.

Read it in this order when resuming:

1. `STATUS.md` — where the project is now and what to do next.
2. `stages/` — the detailed record of each completed stage.
3. `TODO.md` — prioritised open work.
4. `DECISIONS.md` — durable choices and their reasons.
5. `sessions/` — chronological notes from working sessions.
6. `ROADMAP.md` — stage-level plan and acceptance checks.

## Rules

- Update `STATUS.md` whenever a stage or blocker changes.
- Add a stage file when a stage starts or finishes.
- Record decisions that would be expensive to reverse.
- Never record real profile values, pairing tokens, screenshots or audit data.
- Keep the docs in `docs/` user-facing; keep implementation detail here.
- The meta folder is tracked in git. Runtime data is not.

## Current snapshot

- Stage 1 (foundation) is complete.
- Stage 2 (local model, benchmark, document access) is next.
- The initial commit exists on `main`; no remote URL has been supplied yet.
