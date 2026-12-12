---
name: project-kickoff
description: Use when starting a substantial software project or turning a new idea into a repo-adaptive plan and ticket system across stacks, including greenfield work and migrations. Inspect local instructions, select relevant available skills, and create a prioritized backlog. Skip small isolated changes.
---

# Project kickoff

Turn a substantial software goal into a grounded project plan, a suitable ticket system, and incremental implementation when requested. This skill coordinates project discovery and specialist guidance across stacks; it does not replace framework-specific skills.

Use the user's language and respect their explicit stack, platform, workflow, and authorization choices.

## Workflow

1. **Orient.** Confirm the target repository and inspect its `AGENTS.md` instructions, project documentation, manifests, current worktree, and existing ticket or issue tracker. When a ticket system already exists, read only the index/assigned ticket (plus direct dependencies) rather than loading every ticket file. Preserve user changes and follow established conventions. For architecture questions, follow any applicable graph or codebase-analysis skill already configured for the repository.
2. **Select a mode.** Use [work modes](references/work-modes.md) to distinguish greenfield, migration/rewrite, and work in an existing project.
3. **Discover and scope.** Identify the team topology (solo vs. multi-developer or multi-agent, contributor count, and role split). For greenfield work, establish users, key workflows, constraints, success measures, MVP, non-goals, and major unknowns. For migrations, map the existing implementation and contracts. Ask only for decisions that materially change scope or architecture; state reasonable assumptions for the rest.
4. **Route to specialist guidance.** Inspect the skills available in the current session. Load relevant skills before stack-specific implementation or other specialized work. If another skill owns a substantial workflow such as architecture, scaffolding, or framework implementation, route that part to it and avoid competing plans or duplicate instructions. Keep this skill stack-agnostic; do not assume a skill exists when it does not.
5. **Plan.** Propose only the architecture and project artifacts needed for the first useful outcome. Keep durable repository rules in `AGENTS.md`, product requirements and decisions in project docs, and changing work in the ticket source of truth. Do not create or overwrite `AGENTS.md` without a concrete need; when working in multi-developer/multi-agent mode, add the neutral coordination, role-based prefix, and strict `<PREFIX>-NNN` rules to `AGENTS.md` without naming `project-kickoff` or `kickoff-board` in shared repository files.
6. **Create tickets.** Follow [ticket guidance](references/ticketing.md). Prefer the project's current tracker and ticket format. If none exists and the initiative is substantial, use the simple Markdown fallback there. Build a prioritized, dependency-aware plan around reviewable user or system outcomes; keep speculative work marked as discovery. When more than one developer or coding agent will work in parallel, make the first ticket (`-001`) a **Foundation / Contract Freeze** ticket to lock shared contracts before parallel feature tickets begin.
7. **Implement when requested.** Work through the user's requested ticket or first unblocked priority. In multi-developer/multi-agent mode, run `git fetch` and verify no remote branch or claim already exists for the ticket before starting, then work on its dedicated branch (or dedicated Git worktree when running multiple agents locally; never check out a branch already used by another worktree). Re-read only the target ticket's acceptance criteria, local instructions, and relevant specialist skills. Keep scope controlled, record blockers, and update the ticket and handoff concisely (file/symbol pointers and exact next step) with actual progress.
8. **Hand off.** Report the chosen mode and stack, assumptions, first release scope, skills consulted, artifacts or tickets changed, verification status, dependencies, and decisions still needed. If the user asked for planning only, stop at the reviewable plan.

## Decisions and boundaries

- An existing repository and its current instructions take precedence over a generic starter layout. Do not add parallel trackers or duplicate status sources.
- Respect a stack the user chose. For an unspecified greenfield stack, inspect constraints, compare plausible options briefly, and ask only if the trade-off cannot be inferred and matters.
- Validate high-risk unknowns early through a narrowly scoped investigation ticket (for example, hardware compatibility, a required API, file-format support, or deployment limits) before making broad architectural commitments.
- When a commercial application is a reference, derive neutral functional requirements from authorized evidence. Keep evidence and uncertainty traceable; use independently written code, names, text, and assets. Do not bypass access controls or imply that a clean-room process itself grants legal permission.
- Define a verification plan in tickets. Follow the user's request and applicable repository instructions about which checks to run; report what was and was not verified accurately.
- In parallel multi-developer or multi-agent mode, every ticket must define explicit file ownership (`Allowed paths` and `Do not touch`) and a unique `Branch` so concurrent agents do not cause merge conflicts or duplicate work across devices.

