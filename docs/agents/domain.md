# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

This repo is **single-context**: one `GLOSSARY.md` and one `docs/adr/` at the root, covering `backend/`, `frontend/`, and `mcp-server/` together.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root — the ubiquitous language. The root `CLAUDE.md` imports it, so it is already loaded.
- **`docs/adr/`** — the ADRs that touch the area you're about to work in.

The architectural rules live in `backend/CLAUDE.md`, the cross-cutting ones in the root `CLAUDE.md`; treat both as authoritative where they overlap with anything here.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal — either you're inventing language the project doesn't use (reconsider) or there's a real gap. Record resolved terms and decisions with `/domain-modeling` (reached via `/grill-with-docs` and `/improve-codebase-architecture`), which updates `GLOSSARY.md` and adds ADRs.

## Review a diff's names

A review of a diff reports on its names as well as its behaviour. Read every
name the diff adds or changes: types, functions, fields, API fields, table
columns, UI copy, test names, comments and the commit messages. Report:

- **An avoided word**: a word a glossary entry lists under _Avoid_, used for
  that entry's concept. Judge by meaning: `session` for a database session is
  fine, `session` for a Reading Session is not.
- **A second name**: a new word for a concept the glossary or the code already
  names. Search the code for the existing name before calling a word new.
- **An unrecorded concept**: a domain concept the diff introduces that has no
  glossary entry. The fix is an entry in the same PR.
- **A stale entry**: a glossary entry the diff makes untrue.

Give each finding as the file and line, the word used, and the term to use
instead.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0001 (read models and query services) — but worth reopening because…_
