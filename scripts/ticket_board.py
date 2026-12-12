#!/usr/bin/env python3
"""CLI validator and README sync tool for project-kickoff ticket boards.

Uses Python stdlib only. Run from any project root:
    kickoff-board --validate
    kickoff-board --dir D:\\my-project --sync-readme --validate
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_STATUSES = {"TODO", "IN_PROGRESS", "BLOCKED", "DONE"}
PLACEHOLDER_BRANCHES = {"", "-", "none", "n/a", "unassigned", "tbd"}
BOARD_START_MARKER = "<!-- TICKET_BOARD_START -->"
BOARD_END_MARKER = "<!-- TICKET_BOARD_END -->"
TICKET_FILE_RE = re.compile(r"^([A-Z][A-Z0-9]+-\d+)\.md$")
HEADING_RE = re.compile(r"^#\s+([A-Z][A-Z0-9]+-\d+)(?:\s*[:\-–]\s*|\s+)(.+)$", re.M)
META_RE = re.compile(r"^(Status|Phase|Depends|Owner|Branch|Updated)\s*:\s*(.+)$", re.I | re.M)
SECTION_RE = re.compile(r"^##\s+(.+)$", re.M)
CHECK_DONE_RE = re.compile(r"^\s*-\s+\[[xX]\]\s+(.+)$", re.M)
CHECK_TODO_RE = re.compile(r"^\s*-\s+\[\s\]\s+(.+)$", re.M)
TICKET_ID_RE = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")


def resolve_tickets_dir(target: Path) -> tuple[Path, Path]:
    """Return (repo_root, tickets_dir) requiring target to be the project root."""
    resolved = target.resolve()
    tickets_dir = resolved / "tickets"
    if tickets_dir.is_dir():
        return resolved, tickets_dir
    raise FileNotFoundError(
        f"Run this command from the project root containing a 'tickets/' directory (current: {resolved})"
    )


def strip_code_fences(text: str) -> str:
    """Remove fenced code blocks so prompt examples are not parsed as ticket links."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def parse_sections(content: str) -> list[dict[str, str]]:
    """Split markdown body into ordered ## sections."""
    matches = list(SECTION_RE.finditer(content))
    sections: list[dict[str, str]] = []
    for idx, match in enumerate(matches):
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
        sections.append(
            {
                "heading": match.group(1).strip(),
                "body": content[start:end].strip(),
            }
        )
    return sections


def parse_ticket_file(path: Path, repo_root: Path) -> dict[str, Any]:
    """Parse a single <PREFIX>-NNN.md ticket file."""
    content = path.read_text(encoding="utf-8-sig")
    file_match = TICKET_FILE_RE.match(path.name)
    file_id = file_match.group(1) if file_match else path.stem

    heading_match = HEADING_RE.search(content)
    if heading_match:
        ticket_id = heading_match.group(1).strip()
        title = heading_match.group(2).strip()
    else:
        ticket_id = file_id
        first_line = next((ln.strip("# ").strip() for ln in content.splitlines() if ln.strip()), path.stem)
        title = first_line

    meta: dict[str, str] = {}
    for key, val in META_RE.findall(content):
        norm_key = key.capitalize()
        if norm_key not in meta:
            meta[norm_key] = val.strip()

    raw_depends = meta.get("Depends", "none").strip()
    if raw_depends.lower() in {"", "none", "-", "n/a"}:
        depends: list[str] = []
    else:
        depends = [d.strip() for d in raw_depends.split(",") if d.strip()]

    status = meta.get("Status", "TODO").upper()
    phase = meta.get("Phase", "Unassigned")
    owner = meta.get("Owner", "unassigned")
    branch = meta.get("Branch", "").strip()
    updated = meta.get("Updated", "")

    done_items = CHECK_DONE_RE.findall(content)
    todo_items = CHECK_TODO_RE.findall(content)
    sections = parse_sections(content)

    handoff = ""
    for sec in sections:
        if sec["heading"].lower().startswith("handoff"):
            handoff = sec["body"]
            break

    rel_path = path.relative_to(repo_root).as_posix()
    return {
        "id": ticket_id,
        "file_id": file_id,
        "title": title,
        "path": rel_path,
        "status": status,
        "phase": phase,
        "depends": depends,
        "owner": owner,
        "branch": branch,
        "updated": updated,
        "criteria_done": len(done_items),
        "criteria_total": len(done_items) + len(todo_items),
        "unchecked_criteria": todo_items,
        "handoff": handoff,
        "sections": sections,
    }


def load_board_data(target: Path) -> dict[str, Any]:
    """Load, validate, and enrich all tickets from a project-kickoff repository."""
    repo_root, tickets_dir = resolve_tickets_dir(target)
    tickets: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []

    ticket_files = sorted(
        p for p in tickets_dir.glob("*.md") if TICKET_FILE_RE.match(p.name)
    )
    if not ticket_files:
        raise FileNotFoundError(f"No <PREFIX>-NNN.md files found in {tickets_dir}")

    for path in ticket_files:
        try:
            ticket = parse_ticket_file(path, repo_root)
        except OSError as exc:
            warnings.append(f"{path.name}: failed to read ({exc})")
            continue
        tid = ticket["id"]
        if tid != ticket["file_id"]:
            warnings.append(f"{path.name}: heading ID '{tid}' differs from filename '{ticket['file_id']}'")
        if tid in tickets:
            warnings.append(f"{path.name}: duplicate ticket ID '{tid}'")
            continue
        tickets[tid] = ticket

    # Inspect tickets/README.md for duplicates or missing entries
    readme_path = tickets_dir / "README.md"
    readme_ids: list[str] = []
    if readme_path.is_file():
        readme_text = strip_code_fences(readme_path.read_text(encoding="utf-8-sig"))
        # Count list-item (`- [ID]`) or synced board table (`| [ID]`) references so prose mentions aren't flagged
        for line in readme_text.splitlines():
            stripped = line.strip()
            if stripped.startswith(("-", "*")):
                found = TICKET_ID_RE.findall(stripped)
                if found:
                    readme_ids.append(found[0])
            elif stripped.startswith("|") and not stripped.startswith("| ---"):
                first_cell = stripped.split("|", 2)[1].strip() if stripped.count("|") >= 2 else ""
                found = TICKET_ID_RE.findall(first_cell)
                if found:
                    readme_ids.append(found[0])
        readme_counts = Counter(readme_ids)
        for tid, count in sorted(readme_counts.items()):
            if count > 1:
                warnings.append(f"tickets/README.md: '{tid}' listed {count} times")
        if readme_ids:
            missing_in_readme = sorted(set(tickets) - set(readme_ids))
            for tid in missing_in_readme:
                warnings.append(f"tickets/README.md: '{tid}' exists as file but is not listed in index")

    # Validate statuses, dependencies, cycles, and DONE rules
    for tid, t in tickets.items():
        if t["status"] not in VALID_STATUSES:
            warnings.append(f"{tid}: unknown Status '{t['status']}'")
        if len(set(t["depends"])) != len(t["depends"]):
            warnings.append(f"{tid}: duplicate entries in Depends")
        for dep in t["depends"]:
            if dep not in tickets:
                warnings.append(f"{tid}: missing dependency '{dep}'")
        if t["status"] == "DONE":
            if t["unchecked_criteria"]:
                warnings.append(f"{tid}: marked DONE but has {len(t['unchecked_criteria'])} unchecked criteria")
            incomplete_deps = [d for d in t["depends"] if d in tickets and tickets[d]["status"] != "DONE"]
            if incomplete_deps:
                warnings.append(f"{tid}: marked DONE before dependencies finished ({', '.join(incomplete_deps)})")

    visited: set[str] = set()
    active: set[str] = set()

    def visit(tid: str) -> None:
        if tid in active:
            warnings.append(f"Dependency cycle detected involving '{tid}'")
            return
        if tid in visited or tid not in tickets:
            return
        active.add(tid)
        for dep in tickets[tid]["depends"]:
            visit(dep)
        active.remove(tid)
        visited.add(tid)

    for tid in tickets:
        visit(tid)

    # Validate unique non-placeholder Branch assignments across tickets
    branch_owners: dict[str, list[str]] = {}
    for tid, t in tickets.items():
        branch = t.get("branch", "").strip()
        if branch.lower() not in PLACEHOLDER_BRANCHES:
            branch_owners.setdefault(branch, []).append(tid)
    for branch, tids in sorted(branch_owners.items()):
        if len(tids) > 1:
            warnings.append(f"Duplicate Branch '{branch}' used by: {', '.join(sorted(tids))}")

    # Enrich readiness, reverse dependencies, and companion suggestions
    unblocks_map: dict[str, list[str]] = {tid: [] for tid in tickets}
    for tid, t in tickets.items():
        for dep in t["depends"]:
            if dep in unblocks_map:
                unblocks_map[dep].append(tid)

    for tid, t in tickets.items():
        blocked_by = [
            d for d in t["depends"] if d in tickets and tickets[d]["status"] != "DONE"
        ]
        missing_deps = [d for d in t["depends"] if d not in tickets]
        is_ready = t["status"] == "TODO" and not blocked_by and not missing_deps
        t["ready"] = is_ready
        t["blocked_by"] = blocked_by
        t["unblocks"] = sorted(unblocks_map[tid])
        if is_ready:
            t["board_column"] = "READY"
        elif t["status"] == "TODO":
            t["board_column"] = "WAITING"
        else:
            t["board_column"] = t["status"] if t["status"] in VALID_STATUSES else "WAITING"

    # Compute companion suggestions for each ticket
    for tid, t in tickets.items():
        unblocked_next: list[dict[str, str]] = []
        for child_id in t["unblocks"]:
            child = tickets[child_id]
            if child["status"] != "TODO":
                continue
            other_incomplete = [
                d for d in child["depends"]
                if d != tid and (d not in tickets or tickets[d]["status"] != "DONE")
            ]
            if not other_incomplete:
                unblocked_next.append({
                    "id": child_id,
                    "title": child["title"],
                    "phase": child["phase"],
                    "reason": f"Unblocked right after {tid} finishes",
                })

        same_phase_ready: list[dict[str, str]] = []
        other_ready: list[dict[str, str]] = []
        for other_id, other in tickets.items():
            if other_id == tid or not other["ready"]:
                continue
            item = {
                "id": other_id,
                "title": other["title"],
                "phase": other["phase"],
                "reason": "Same phase & READY" if other["phase"] == t["phase"] else "READY (all deps DONE)",
            }
            if other["phase"] == t["phase"]:
                same_phase_ready.append(item)
            else:
                other_ready.append(item)

        t["companions"] = {
            "unblocked_next": unblocked_next[:6],
            "same_phase_ready": same_phase_ready[:6],
            "other_ready": other_ready[:6],
        }

    ordered_tickets = list(tickets.values())
    counts = Counter(t["board_column"] for t in ordered_tickets)
    phases_seen: list[str] = []
    for t in ordered_tickets:
        if t["phase"] not in phases_seen:
            phases_seen.append(t["phase"])

    has_agents_md = (repo_root / "AGENTS.md").is_file()
    payload = {
        "project_name": repo_root.name,
        "repo_root": str(repo_root),
        "tickets_dir": str(tickets_dir),
        "has_agents_md": has_agents_md,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "total": len(ordered_tickets),
            "READY": counts.get("READY", 0),
            "IN_PROGRESS": counts.get("IN_PROGRESS", 0),
            "WAITING": counts.get("WAITING", 0),
            "BLOCKED": counts.get("BLOCKED", 0),
            "DONE": counts.get("DONE", 0),
        },
        "phases": phases_seen,
        "warnings": warnings,
        "tickets": ordered_tickets,
    }
    digest_source = json.dumps(
        {
            "counts": payload["counts"],
            "warnings": warnings,
            "tickets": ordered_tickets,
        },
        sort_keys=True,
    ).encode("utf-8")
    payload["hash"] = hashlib.sha256(digest_source).hexdigest()[:16]
    return payload


def _md_cell(value: str) -> str:
    """Escape markdown table cell delimiters and normalize whitespace."""
    return value.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def render_readme_board_block(payload: dict[str, Any]) -> str:
    """Render the idempotent Markdown summary table block for tickets/README.md."""
    lines = [
        BOARD_START_MARKER,
        "| ID | Title | Owner | Branch | Depends | Readiness | Status |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for t in payload["tickets"]:
        ticket_link = f"[{t['id']}]({Path(t['path']).name})"
        title = _md_cell(t["title"])
        owner = _md_cell(t["owner"])
        branch = _md_cell(t.get("branch") or "-")
        depends = _md_cell(", ".join(t["depends"]) if t["depends"] else "none")
        readiness = _md_cell(t["board_column"])
        status = _md_cell(t["status"])
        lines.append(f"| {ticket_link} | {title} | {owner} | {branch} | {depends} | {readiness} | {status} |")
    lines.append(BOARD_END_MARKER)
    return "\n".join(lines)


def sync_readme(target: Path, payload: dict[str, Any] | None = None) -> Path:
    """Idempotently update tickets/README.md with the current ticket summary table."""
    _, tickets_dir = resolve_tickets_dir(target)
    board_data = payload if payload is not None else load_board_data(target)
    block = render_readme_board_block(board_data)
    readme_path = tickets_dir / "README.md"

    if readme_path.is_file():
        existing = readme_path.read_text(encoding="utf-8-sig")
        start_idx = existing.find(BOARD_START_MARKER)
        end_idx = existing.find(BOARD_END_MARKER)
        if start_idx != -1 and end_idx != -1 and start_idx < end_idx:
            updated = (
                existing[:start_idx]
                + block
                + existing[end_idx + len(BOARD_END_MARKER):]
            )
            if not updated.endswith("\n"):
                updated += "\n"
        else:
            trimmed = existing.rstrip()
            updated = f"{trimmed}\n\n{block}\n" if trimmed else f"{block}\n"
    else:
        updated = f"# Tickets\n\n{block}\n"

    readme_path.write_text(updated, encoding="utf-8", newline="\n")
    return readme_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir",
        default=".",
        help="Target project root or tickets/ directory (default: current directory)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate tickets and print summary/warnings (default if no flag is given)",
    )
    parser.add_argument(
        "--sync-readme",
        action="store_true",
        help="Idempotently sync the ticket summary table in tickets/README.md",
    )
    args = parser.parse_args()
    target = Path(args.dir)

    try:
        payload = load_board_data(target)
    except (FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.sync_readme:
        try:
            readme_path = sync_readme(target, payload)
        except OSError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"Synced {readme_path} ({payload['counts']['total']} tickets).")
        if not args.validate:
            return 0

    c = payload["counts"]
    print(
        f"{payload['project_name']}: {c['total']} tickets | "
        f"READY={c['READY']} IN_PROGRESS={c['IN_PROGRESS']} "
        f"WAITING={c['WAITING']} BLOCKED={c['BLOCKED']} DONE={c['DONE']}"
    )
    if payload["warnings"]:
        print("Warnings:")
        for w in payload["warnings"]:
            print(f"  - {w}")
        return 1
    print("Valid: no warnings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
