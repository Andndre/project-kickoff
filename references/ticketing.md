# Ticket system

Read this reference when creating, prioritizing, or continuing project tickets.

## Pick the source of truth

1. Use the repository's existing issue tracker, board, or ticket files when present.
2. Do not mirror its state in another file. An index may link and summarize tickets, but each ticket or tracker should have one canonical status.
3. If the project has no tracker and the work is large enough to need continuity, use a small repository-local Markdown system unless the user prefers another tool:
   - `tickets/README.md` for purpose, priority, dependencies, and links;
   - one `tickets/<PROJECT>-NNN.md` file per ticket, using a short project prefix;
   - statuses such as `TODO`, `IN_PROGRESS`, `BLOCKED`, and `DONE`, unless the project already uses different terms.
4. Keep the system easy to maintain. Add validation scripts or automation only when the volume and repeated failure modes justify them. Reuse existing validators when available.

For repositories using the Markdown fallback (`tickets/README.md` + `tickets/<PREFIX>-NNN.md`), you can inspect readiness, validate dependencies, and sync the index table with `kickoff-board` (installed globally via this skill):

```powershell
kickoff-board --dir .
kickoff-board --dir . --validate
kickoff-board --dir . --sync-readme
```

For example, a mature Markdown fallback uses an index pointing to canonical per-ticket files, lets dependencies determine readiness, and adds a lightweight validator for IDs, required sections, dependency cycles, and completion criteria only when ticket volume warrants it. Keep identifiers, sections, and evidence layouts tailored to the repository.

## Ticket content

Use the existing template when one exists. Otherwise, include the fields needed to make the work independently understandable:

- **ID and title:** stable identifier and concise outcome.
- **Status, owner, phase, dependencies, updated date:** only as supported by the chosen tracker.
- **Outcome:** the user or system behavior delivered.
- **Context:** why it matters, relevant evidence, constraints, and minimum background for a new agent session.
- **Scope and boundary:** what this ticket covers and what it leaves for follow-up.
- **Acceptance criteria:** observable, checkable conditions; avoid implementation-only criteria.
- **Verification plan:** relevant tests, manual steps, hardware checks, or review evidence, with actual results added on completion.
- **Handoff:** current state, blockers, decisions, and the exact next step if work spans sessions.

For larger work, group tickets into milestones or epics. Split by user-visible workflow or an independently valuable technical outcome, not by arbitrary file or function count. An investigation ticket should have a question to answer and a concrete output, such as a compatibility matrix, benchmark, or architecture decision.

## Minimal Markdown index template (`tickets/README.md`)

Use this only when the repository has no established tracker. Keep canonical status in each ticket file rather than mirroring it manually here. If you use `kickoff-board --sync-readme`, you do **not** need a duplicate `## Active order` bullet list—keep only the `<!-- TICKET_BOARD_START -->` ... `<!-- TICKET_BOARD_END -->` block.

```markdown
# Tickets

Short project purpose and how work is prioritized.

<!-- TICKET_BOARD_START -->
<!-- TICKET_BOARD_END -->
```

## Minimal Markdown ticket template

Use this only when the repository has no established template. Rename or remove fields that do not help the project.

```markdown
# APP-001 Short outcome-oriented title

Status: TODO
Phase: MVP
Depends: none
Owner: unassigned
Branch: feat/APP-001-short-slug
Updated: YYYY-MM-DD

## Outcome

What user or system behavior will this ticket deliver?

## Scope and boundary

- In scope:
- Out of scope:
- Allowed paths:
- Do not touch:

## Context minimum

What must a new agent session know before starting?

## Acceptance criteria

- [ ] Observable completion condition

## Verification

- Planned:
- Actual:

## Handoff

Blockers, decisions, and exact next step when work is not complete.
```

## Prioritize and execute

- Show the next useful slice and its dependencies; do not fabricate a complete backlog while requirements remain uncertain.
- Keep tickets small enough for one agent to understand, implement, and review as a coherent change. Avoid both catch-all tickets and tiny tasks with no independent outcome.
- Start work by reading **only** the assigned ticket (and direct dependencies if needed), repository instructions, and relevant specialist skills—avoid loading every file in `tickets/` into context. Preserve in-progress work and user changes.
- Keep `Context minimum` and `Handoff` token-efficient: use `path/to/file` and symbol pointers, final decisions, and the exact next step instead of long prose summaries.
- Mark work `DONE` only when all acceptance criteria are met and actual verification evidence is recorded. For `BLOCKED`, record the reason and what will unblock it.
- When a ticket grows or reveals new scope, update the plan and create focused follow-up tickets. Keep parent/child dependencies acyclic and limited to actual prerequisites.
- When ending a session mid-ticket, retain its in-progress state and write a handoff that lets another agent continue without replaying the whole investigation.

## Multi-developer / multi-agent coordination

When two or more developers or coding agents work in parallel, apply these rules on top of the solo workflow:

1. **Foundation / Contract Freeze (`-001`):** Make the first ticket (`<PREFIX>-001`) lock shared contracts before parallel feature work starts—database schema and migrations, dummy seeders, shared route mounts, layout/partials structure, and repository rules in `AGENTS.md`. Parallel feature tickets must `Depends` on `-001` rather than on each other.
2. **Explicit File Ownership:** Every parallel ticket must define `Allowed paths` (files or directories the ticket may modify) and `Do not touch` (shared or locked files) inside `## Scope and boundary` to prevent merge conflicts across concurrent agents.
3. **Branch, Remote Claim & Sync per Ticket:** Assign `Owner` and a dedicated `Branch` (for example, `feat/APP-002-short-slug`) at kickoff. Avoid assigning two active tickets to the same branch. Before an agent starts a `READY` ticket on any device, run `git fetch` and verify that the ticket's branch (or a claim commit/PR) does not already exist on the remote. When claiming a ticket (`Status: IN_PROGRESS` + `Owner`), push the claim/branch immediately (or claim via a remote tracker) so other devices do not pick up the same ticket.
4. **Zero-Token Board Sync:** During feature implementation, an agent may only update the canonical `Status:` inside its own ticket file (`tickets/<PREFIX>-NNN.md`) before committing. Never edit `tickets/README.md` manually during feature work, and do not re-read `tickets/README.md` on every ticket session; regenerate the summary table using `kickoff-board --sync-readme` locally or via CI on push/merge.
5. **Role/Domain Ticket Prefixes:** When multiple contributors create or expand tickets in parallel branches, assign distinct uppercase prefixes per domain or owner (for example, `CORE-NNN` for shared contracts, `BE-NNN` for backend, `FE-NNN` for frontend) to prevent numbering collisions. Always use integer numbers (`<PREFIX>-NNN.md`); never use letter or dot suffixes like `BE-001a.md` or `BE-001.1.md`.

### Neutral `AGENTS.md` snippet for target repos

When setting up a multi-developer or multi-agent repository, add these rules to the target repo's `AGENTS.md` (without referencing `project-kickoff`, `kickoff-board`, or external skill repos so repository rules remain self-contained and tool-agnostic):

```markdown
## Ticket & Multi-Device Coordination

- **Ticket naming & prefixes:** Use `tickets/<PREFIX>-NNN.md` with integer IDs only (never `BE-001a` or `BE-001.1`). Assign one prefix per domain/role to avoid numbering collisions when creating or expanding tickets in parallel (e.g., `CORE-*` for shared contracts, `BE-*` for backend, `FE-*` for frontend).
- **Required ticket fields:** Include `Status` (`TODO`, `IN_PROGRESS`, `BLOCKED`, `DONE`), `Phase`, `Depends`, `Owner`, `Branch`, `## Scope and boundary` (`Allowed paths` and `Do not touch`), `## Acceptance criteria`, `## Verification`, and `## Handoff`.
- **Remote claim before starting:** Run `git fetch` first to verify no remote branch or PR already exists for the ticket. Check out the ticket's dedicated `Branch`, set `Status: IN_PROGRESS` and `Owner`, and push the claim/branch immediately so other devices do not pick up the same ticket.
- **File ownership:** Only modify files listed in `Allowed paths` and never touch files in `Do not touch`.
- **Token-efficient reading & handoff:** Read only the assigned ticket file (plus direct dependencies if needed)—do not scan all files in `tickets/`. Keep `Context minimum` and `Handoff` concise using `path/to/file` and symbol pointers, final decisions, and the exact next step.
- **Index hygiene:** Do not manually edit the synced summary table in `tickets/README.md` during feature work.
```

### Parallel worktree execution

When running multiple coding agents concurrently on the same machine, isolate each agent in its own Git worktree:

1. **Assign before spawning:** Assign each agent a distinct `READY` ticket and unique `Branch` before creating worktrees so two agents never claim the same ticket.
2. **Create & bootstrap per ticket:** From the updated base branch (after `-001` contract freeze), create one worktree per ticket:
   ```powershell
   git worktree add ../wt-APP-002 -b feat/APP-002-short-slug
   ```
   Copy required gitignored files (such as `.env`) and install/sync dependencies (`uv sync`, `pnpm install`, etc.) inside the new worktree before running verification.
3. **Stay inside the worktree:** Each agent must work strictly inside its assigned worktree directory and `Allowed paths`. Never run `git checkout` on a branch already active in another worktree (`git worktree list`), and do not modify the main worktree.
4. **Merge, sync & cleanup:** Once verified and marked `DONE`, merge or PR the branch back into `main`, run `kickoff-board --dir . --sync-readme --validate` on `main`, and remove the finished worktree (`git worktree remove ../wt-APP-002`).

### Board sync and CI automation

Run `--sync-readme` to idempotently update the `<!-- TICKET_BOARD_START -->` ... `<!-- TICKET_BOARD_END -->` table in `tickets/README.md` without touching custom notes outside those markers:

```powershell
kickoff-board --dir . --sync-readme
```

To auto-sync `tickets/README.md` when ticket files are pushed or merged to `main`, add `.github/workflows/sync-tickets.yml` (either run from the packaged CLI via `uvx` if the skill repo is accessible, or vendor `scripts/ticket_board.py` into the project repo):

```yaml
name: Sync Ticket Board

on:
  push:
    branches: [main]
    paths:
      - "tickets/**"

permissions:
  contents: write

jobs:
  sync:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - name: Sync tickets/README.md
        # For private skill repos without CI token access, vendor scripts/ticket_board.py and run:
        # uv run scripts/ticket_board.py --dir . --sync-readme --validate
        run: uvx --from git+https://github.com/Andndre/project-kickoff.git kickoff-board --dir . --sync-readme --validate
      - name: Commit updated board
        run: |
          if ! git diff --quiet tickets/README.md; then
            git config user.name "github-actions[bot]"
            git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
            git add tickets/README.md
            git commit -m "chore(tickets): sync ticket board"
            git push
          fi
```

