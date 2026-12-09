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
└── references/
    ├── work-modes.md          # Discovery & scoping rules per project mode
    └── ticketing.md           # Source-of-truth rules and minimal Markdown ticket template
```

## Installation

Clone or symlink this directory into your agent's skills folder, for example:

```bash
# Example for local agent skills
ln -s /path/to/project-kickoff ~/.agents/skills/project-kickoff
```
