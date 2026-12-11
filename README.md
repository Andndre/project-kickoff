# project-kickoff

A stack-agnostic agent skill for turning a substantial software idea or initiative into a grounded project plan, an adaptive ticket system, and incremental implementation.

## What It Does

- **Orients to the repository** by inspecting `AGENTS.md`, existing docs, manifests, worktree state, and any existing issue/ticket tracker.
- **Selects the right work mode** (`greenfield`, `migration/rewrite`, `existing project`, or a combination).
- **Routes to specialist skills** available in the active session instead of duplicating framework-specific workflows.
- **Establishes a single source of truth for tickets**, preferring the repo's existing tracker and falling back to a minimal Markdown ticket layout (`tickets/README.md` + `tickets/<PROJECT>-NNN.md`) only when needed.
- **Supports controlled execution and clean handoffs** with explicit acceptance criteria, verification plans, and session-resumable state.

## When to Use

- Starting a greenfield software project.
- Planning a migration or rewrite of an existing application.
- Scoping a substantial multi-ticket feature or initiative in an existing repository.

**Skip** for small, isolated changes or single-task bug fixes.

## Structure

```text
project-kickoff/
├── SKILL.md                   # Core workflow, boundaries, and routing rules
├── scripts/
│   └── ticket_board.py        # Read-only local ticket visualizer (10s auto-refresh) & validator
└── references/
    ├── work-modes.md          # Discovery & scoping rules per project mode
    └── ticketing.md           # Source-of-truth rules and minimal Markdown ticket template
```

## Installation

### Via `npx skills` (Recommended for Gemini & other AI agents)

Works even when the repository is private (uses your local `git` / `gh` credentials or SSH key). Add `--bypass-audit` for private repos:

```powershell
# From private GitHub repo (HTTPS or SSH)
npx skills add https://github.com/Andndre/project-kickoff.git -g -a '*' -y --bypass-audit
# or
npx skills add git@github.com:Andndre/project-kickoff.git -g -a '*' -y --bypass-audit

# From local directory (symlinks by default; add --copy to copy files instead)
npx skills add D:\skills\project-kickoff -g -a '*' -y
```

To update after pushing changes:

```powershell
npx skills update project-kickoff -g -y
```

## Ticket Visualizer (Read-Only, Local)

Run from any project root that uses `tickets/` (`tickets/README.md` + `tickets/<PREFIX>-NNN.md`):

```powershell
uv run D:\skills\project-kickoff\scripts\ticket_board.py
# Or validate only (no server):
uv run D:\skills\project-kickoff\scripts\ticket_board.py --validate
```

Features:
- Read-only local web board & phase roadmap with **10-second auto-refresh** (smart diffing preserves scroll/drawer state).
- Health linter for duplicate index entries, missing dependencies, dependency cycles, and `DONE` tickets with unchecked criteria.
- **Copy Prompt** builder in the ticket drawer to start a new AI session for a single ticket or batch with dependency-aware companion tickets.
