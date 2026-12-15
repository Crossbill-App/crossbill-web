---
name: ship-ticket
description: Implement a GitHub issue end-to-end and open a PR. Use when the user asks to ship, implement or deliver a ticket by its issue number and expects a finished PR back.
---

# Ship a ticket

Given issue number $ARGUMENTS:

1. **Read the ticket.** Run `gh issue view $ARGUMENTS --comments`. If the scope
   is ambiguous, ask before writing code.
2. **Branch from fresh main.** Follow the `start-github-ticket` skill for the
   board status and the branch: `git switch main && git pull`, then a branch
   named `issue-$ARGUMENTS-<slug>`. Use a worktree under `.worktrees/` when
   other agents are active in the checkout. `git branch --show-current` must
   not print `main` before the first commit.
3. **Tests first, then the change.** Write the failing tests, then implement.
   Touch only what the ticket names: leave unused code, ordering and behaviour
   outside it alone, and list such findings as follow-up tickets.
4. **Review and simplify.** Run a report-only review subagent on the diff, then
   `/simplify`. Apply the fixes. The reviewer also reviews the diff's names,
   as `docs/agents/domain.md` describes; say so in its prompt.
5. **Run CI locally.** Run each step of `.github/workflows/ci.yml` for the
   areas the diff touches, with the commands exactly as the workflow has them.
   That covers formatting, lint, type checks, the test suites and jscpd under
   its threshold. After an endpoint change, run `make api-client` and commit
   the result.
6. **Open the PR.** Push, run `gh pr create` with `Fixes #$ARGUMENTS` in the
   body, then `gh pr checks --watch` until the PR's own CI run passes.
7. **Report.** Give the PR URL, the CI result and any follow-up tickets. Do not
   merge.
