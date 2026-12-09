# Project work modes

Read this reference when the project kickoff needs a mode decision. Use only the relevant section.

## Greenfield

There is no existing implementation that defines the product's expected behavior. Establish:

- users and the jobs they need to complete;
- the end-to-end workflows that matter first;
- current pain points and measurable success criteria;
- platform, hardware, data, privacy, integration, and offline constraints;
- MVP scope and explicit non-goals;
- assumptions, unknowns, and risky technical dependencies.

Write a short product brief and a workflow map only if they help the team make decisions. Sequence work as vertical slices that deliver a usable path. For a desktop or creative app, separate interface work from domain/media/device engines and investigate the riskiest device or rendering integration early.

When a third-party product informs discovery, record what was observed and what remains uncertain. Translate observations into user needs and functional requirements; avoid copying expressive content or implementation details.

## Migration or rewrite

An existing application, its behavior, and its data or integration contracts provide evidence. Inspect the source and project artifacts that the user is authorized to examine. Build a concise compatibility map for the workflows and contracts in scope, including:

- behavior and UI flows to preserve;
- routes, APIs, schemas, file formats, and integrations that external users depend on;
- data migration, rollout, rollback, and operational constraints when relevant;
- intentional behavior changes requested by the user;
- areas with incomplete or conflicting evidence.

Keep the source of truth read-only unless modification is requested. Turn the compatibility map into dependency-aware tickets. Acceptance criteria should demonstrate the target behavior, not merely that code was ported or compiled.

## Existing project work

Use the live repository as the primary context. Read the applicable `AGENTS.md`, current ticket, adjacent code, and relevant documentation. Preserve working architecture and user changes. Identify the smallest coherent outcome that addresses the request; use discovery or an architecture decision only when uncertainty warrants it.

## Mode overlap

A project may combine modes, such as a rewrite with new workflows. State the primary mode, then identify the greenfield portion as new product requirements and the migration portion as compatibility work. Do not silently assume all old behavior must remain or that all existing design choices should be replaced.

