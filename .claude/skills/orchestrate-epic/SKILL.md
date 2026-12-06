---
name: orchestrate-epic
description: Deliver an epic by running one agent per child ticket in parallel worktrees and returning a set of unmerged PRs. Use when the user asks to orchestrate, fan out or deliver a parent ticket or epic by its issue number.
---

# Orchestrate an epic

Given epic number $ARGUMENTS, you are the lead: you plan, spawn and coordinate.
The sub-agents write the code. Nothing is merged.

## 1. Map the tickets

List the epic's open children and read each one with its comments:

```bash
gh api repos/Crossbill-App/crossbill-web/issues/$ARGUMENTS/sub_issues \
  --jq '.[] | select(.state == "open") | .number'
```

If that returns nothing, read the task list and `Part of #$ARGUMENTS` links in
the epic body. For each ticket, find in the code what it will touch: files,
Alembic migrations, ADRs, the OpenAPI schema and the plugin-only surface.

Build the dependency graph from two sources: GitHub's blocked-by edges
(`issue_dependencies_summary.blocked_by`), and overlap you found yourself. Two
tickets that edit the same file, or that both add a migration, are ordered
even when neither blocks the other.

A ticket whose scope is unclear is not spawned. It goes in the final table as
an open question.

## 2. Write the coordination file

Write `.worktrees/coordination-$ARGUMENTS.md` in the main checkout. The
directory is git-ignored and every agent can read the file by absolute path.
It holds:

- **Merge order**: the tickets in the order their PRs should merge.
- **Migration numbers**: migrations are numbered in sequence
  (`backend/alembic/versions/NNN_<slug>.py`). Reserve the next free numbers in
  merge order, one line per ticket, with the `down_revision` each must use.
- **File ownership**: for each file two tickets both need, which ticket owns
  it and what the other may add to it.
- **Wave**: which tickets start now and which wait for a named upstream PR.

Show the user the graph and this file's content before spawning, and go ahead
unless they object.

## 3. Spawn one agent per unblocked ticket

Each agent gets its own worktree, set up as the `start-github-ticket` skill
describes: `git worktree add .worktrees/<slug> -b issue-<n>-<slug>`, with the
git-ignored `.env` copied in. Spawn the first wave in one message so the
agents run in parallel.

An agent starts cold, so its first prompt carries everything:

- The ticket number, and the instruction to follow the `ship-ticket` skill
  from its step 3: failing tests first, implement, report-only review
  subagent, `/simplify`, the CI steps run locally until they pass, then a PR.
- The worktree path and branch. It works there and nowhere else.
- The absolute path of the coordination file, and its own lines from it: the
  reserved migration number and `down_revision`, the files it owns, the files
  it must leave to a sibling.
- The scope rule from `CLAUDE.md`: touch only what the ticket names; report
  unused code, ordering or behaviour outside it as a follow-up, and do not
  change it.
- The PR body states `Fixes #<n>` and its place in the merge order, naming
  the PR it must merge after.
- What to report back: PR URL, CI result, follow-ups, open questions, and any
  disagreement with the ticket stated plainly.

## 4. Keep the branches in step

When an agent reports, check its claim before passing it on: read the diff
against the ticket and confirm the PR's CI run with `gh pr checks`.

When an upstream PR is ready, rebase each branch that depends on it, renumber
its migration and fix `down_revision` if the reservation changed, and update
the coordination file. Then spawn the next wave. Send a follow-up to a
finished agent with SendMessage; a new Agent call starts cold.

## 5. Report

Do not merge anything. End with one table:

| Ticket | PR | CI | Merge after | Open questions | Decision needed |
|---|---|---|---|---|---|

Below it, list the follow-up tickets the agents proposed and the tickets that
were not started, with the reason.
