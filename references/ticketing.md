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

For repositories using the Markdown fallback (`tickets/README.md` + `tickets/<PREFIX>-NNN.md`), you can inspect readiness, validate dependencies, and generate new-session prompts with the bundled stdlib script (`scripts/ticket_board.py` in this skill):

```powershell
uv run <path-to-project-kickoff>/scripts/ticket_board.py --dir .
uv run <path-to-project-kickoff>/scripts/ticket_board.py --dir . --validate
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

Use this only when the repository has no established tracker. Keep canonical status in each ticket file rather than mirroring it here.

```markdown
# Tickets

Short project purpose and how work is prioritized.

## Active order

- [APP-001](APP-001.md) - Short outcome-oriented title (depends: none)
- [APP-002](APP-002.md) - Next outcome (depends: APP-001)
```

## Minimal Markdown ticket template

Use this only when the repository has no established template. Rename or remove fields that do not help the project.

```markdown
# APP-001 Short outcome-oriented title

Status: TODO
Phase: MVP
Depends: none
Owner: unassigned
Updated: YYYY-MM-DD

## Outcome

What user or system behavior will this ticket deliver?

## Scope and boundary

What is included, and what should remain a follow-up?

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
- Start work by reading the ticket, dependencies, repository instructions, and relevant specialist skills. Preserve in-progress work and user changes.
- Mark work `DONE` only when all acceptance criteria are met and actual verification evidence is recorded. For `BLOCKED`, record the reason and what will unblock it.
- When a ticket grows or reveals new scope, update the plan and create focused follow-up tickets. Keep parent/child dependencies acyclic and limited to actual prerequisites.
- When ending a session mid-ticket, retain its in-progress state and write a handoff that lets another agent continue without replaying the whole investigation.

