#!/usr/bin/env python3
"""Read-only local ticket visualizer and validator for project-kickoff repositories.

Uses Python stdlib only. Run from any project root:
    uv run ticket_board.py
    python ticket_board.py --dir D:\\lumibooth --port 8765
    python ticket_board.py --validate
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import socketserver
import sys
import webbrowser
from collections import Counter
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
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


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Project Kickoff — Ticket Board</title>
<style>
  :root {
    --bg: #f6f7f9;
    --surface: #ffffff;
    --surface-2: #f0f2f6;
    --border: #e2e6ee;
    --text: #111827;
    --muted: #5b6475;
    --accent: #2563eb;
    --accent-soft: #eff6ff;
    --done: #15803d;
    --done-soft: #dcfce7;
    --ready: #0369a1;
    --ready-soft: #e0f2fe;
    --progress: #b45309;
    --progress-soft: #fef3c7;
    --blocked: #b91c1c;
    --blocked-soft: #fee2e2;
    --waiting: #4b5563;
    --waiting-soft: #f3f4f6;
    --shadow: 0 1px 3px rgba(15, 23, 42, 0.06), 0 6px 20px rgba(15, 23, 42, 0.04);
    --radius: 12px;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0b0f17;
      --surface: #121826;
      --surface-2: #1a2234;
      --border: #243047;
      --text: #f3f4f6;
      --muted: #9ca3af;
      --accent: #60a5fa;
      --accent-soft: rgba(59, 130, 246, 0.16);
      --done: #4ade80;
      --done-soft: rgba(34, 197, 94, 0.16);
      --ready: #38bdf8;
      --ready-soft: rgba(56, 189, 248, 0.16);
      --progress: #fbbf24;
      --progress-soft: rgba(251, 191, 36, 0.16);
      --blocked: #f87171;
      --blocked-soft: rgba(248, 113, 113, 0.16);
      --waiting: #9ca3af;
      --waiting-soft: rgba(156, 163, 175, 0.14);
      --shadow: 0 2px 8px rgba(0, 0, 0, 0.35);
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }
  .topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    flex-wrap: wrap;
    gap: 12px 20px;
    align-items: center;
    justify-content: space-between;
  }
  .brand { display: flex; flex-direction: column; gap: 2px; }
  .brand-row { display: flex; align-items: center; gap: 10px; }
  .brand h1 { margin: 0; font-size: 18px; font-weight: 700; letter-spacing: -0.01em; }
  .badge-ro {
    font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
    background: var(--surface-2); color: var(--muted); border: 1px solid var(--border);
  }
  .repo-path { font-size: 12px; color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
  .btn {
    appearance: none; border: 1px solid var(--border); background: var(--surface);
    color: var(--text); padding: 7px 12px; border-radius: 8px; font-size: 13px;
    font-weight: 500; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
    transition: border-color 0.15s, background 0.15s;
  }
  .btn:hover { border-color: var(--accent); }
  .btn.active, .btn-primary {
    background: var(--accent); color: #fff; border-color: var(--accent);
  }
  .btn-primary:hover { filter: brightness(1.08); }
  .input, .select {
    border: 1px solid var(--border); background: var(--surface); color: var(--text);
    padding: 7px 10px; border-radius: 8px; font-size: 13px;
  }
  .input { min-width: 210px; }
  .pulse {
    width: 8px; height: 8px; border-radius: 50%; background: var(--done);
    display: inline-block;
  }
  .pulse.paused { background: var(--muted); }

  .container { max-width: 1480px; margin: 0 auto; padding: 20px 24px 48px; }

  .summary-strip {
    display: grid; grid-template-columns: 1.5fr repeat(5, minmax(95px, 1fr));
    gap: 12px; margin-bottom: 18px;
  }
  @media (max-width: 960px) { .summary-strip { grid-template-columns: repeat(2, 1fr); } }
  .stat-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 12px 14px; box-shadow: var(--shadow);
  }
  .stat-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
  .stat-val { font-size: 22px; font-weight: 700; margin-top: 2px; }
  .meter {
    width: 100%; height: 8px; background: var(--surface-2); border-radius: 999px; overflow: hidden; margin-top: 8px;
  }
  .meter-fill { height: 100%; background: var(--done); transition: width 0.25s ease; }

  .warnings-box {
    background: var(--progress-soft); border: 1px solid var(--progress);
    border-radius: var(--radius); padding: 10px 14px; margin-bottom: 18px; font-size: 13px;
  }
  .warnings-box summary { cursor: pointer; font-weight: 600; color: var(--progress); }
  .warnings-box ul { margin: 8px 0 0 18px; padding: 0; }

  /* Board view */
  .board {
    display: grid; grid-template-columns: repeat(5, minmax(250px, 1fr)); gap: 14px;
    align-items: start; overflow-x: auto; padding-bottom: 8px;
  }
  .col {
    background: var(--surface-2); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 10px; min-height: 200px;
  }
  .col-head {
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 6px 10px; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em;
  }
  .col-count {
    background: var(--surface); border: 1px solid var(--border); border-radius: 999px;
    padding: 1px 8px; font-size: 11px; color: var(--muted);
  }
  .cards { display: flex; flex-direction: column; gap: 10px; }

  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
    padding: 12px; cursor: pointer; transition: transform 0.12s, border-color 0.12s;
    box-shadow: var(--shadow);
  }
  .card:hover { border-color: var(--accent); transform: translateY(-1px); }
  .card-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 6px; }
  .tid { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 700; color: var(--accent); }
  .pill {
    font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; text-transform: uppercase;
  }
  .pill-READY { background: var(--ready-soft); color: var(--ready); }
  .pill-IN_PROGRESS { background: var(--progress-soft); color: var(--progress); }
  .pill-BLOCKED { background: var(--blocked-soft); color: var(--blocked); }
  .pill-DONE { background: var(--done-soft); color: var(--done); }
  .pill-WAITING { background: var(--waiting-soft); color: var(--waiting); }
  .card-title { font-size: 13.5px; font-weight: 600; margin: 0 0 8px; }
  .card-meta { display: flex; flex-wrap: wrap; gap: 6px; font-size: 11px; color: var(--muted); }
  .chip {
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 6px;
    padding: 1px 6px; font-size: 11px;
  }

  /* Roadmap view (Luminara-style phase stepper) */
  .roadmap { display: flex; flex-direction: column; gap: 16px; }
  .phase-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 16px 18px; box-shadow: var(--shadow);
  }
  .phase-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 10px; }
  .phase-title { font-size: 15px; font-weight: 700; margin: 0; }
  .phase-grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; margin-top: 12px;
  }

  /* Detail Drawer */
  .backdrop {
    position: fixed; inset: 0; background: rgba(0,0,0,0.45); z-index: 40;
    display: none; justify-content: flex-end;
  }
  .backdrop.open { display: flex; }
  .drawer {
    width: min(680px, 100vw); height: 100%; background: var(--surface);
    border-left: 1px solid var(--border); overflow-y: auto; padding: 22px 24px 40px;
    display: flex; flex-direction: column; gap: 16px;
  }
  .drawer-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
  .drawer-head h2 { margin: 4px 0 0; font-size: 18px; }
  .meta-grid {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px;
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
    font-size: 12px;
  }
  .dep-btn {
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text);
    border-radius: 6px; padding: 2px 8px; font-size: 12px; cursor: pointer;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }
  .dep-btn:hover { border-color: var(--accent); color: var(--accent); }

  .prompt-box {
    border: 1px solid var(--accent); background: var(--accent-soft);
    border-radius: var(--radius); padding: 14px; display: flex; flex-direction: column; gap: 10px;
  }
  .prompt-box h3 { margin: 0; font-size: 14px; }
  .companion-group { display: flex; flex-direction: column; gap: 6px; }
  .companion-label { font-size: 11px; font-weight: 700; text-transform: uppercase; color: var(--muted); }
  .companion-item {
    display: flex; align-items: flex-start; gap: 8px; background: var(--surface);
    border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px; font-size: 12.5px; cursor: pointer;
  }
  .prompt-preview {
    width: 100%; min-height: 150px; border: 1px solid var(--border); border-radius: 8px;
    background: var(--surface); color: var(--text); padding: 10px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; resize: vertical;
  }
  .sec-block { border-top: 1px solid var(--border); padding-top: 12px; }
  .sec-block h4 { margin: 0 0 6px; font-size: 13.5px; }
  .sec-body { font-size: 13px; white-space: pre-wrap; color: var(--text); }
  .sec-body code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--surface-2); padding: 1px 4px; border-radius: 4px; }
</style>
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <div class="brand-row">
        <h1 id="project-name">Project Kickoff</h1>
        <span class="badge-ro">READ-ONLY</span>
        <span class="badge-ro" id="refresh-badge"><span class="pulse" id="pulse-dot"></span> <span id="countdown-text">10s</span></span>
      </div>
      <div class="repo-path" id="repo-path">Loading...</div>
    </div>
    <div class="controls">
      <input class="input" id="search-input" type="search" placeholder="Filter ID, title, owner..." />
      <select class="select" id="phase-filter"><option value="">All Phases</option></select>
      <button class="btn active" id="view-board">Board</button>
      <button class="btn" id="view-roadmap">Roadmap</button>
      <button class="btn" id="toggle-pause">Pause</button>
      <button class="btn" id="refresh-now">Refresh</button>
    </div>
  </header>

  <main class="container">
    <section class="summary-strip" id="summary-strip"></section>
    <div id="warnings-container"></div>
    <section id="main-view"></section>
  </main>

  <div class="backdrop" id="drawer-backdrop">
    <aside class="drawer" id="drawer"></aside>
  </div>

<script>
const state = {
  data: null,
  lastHash: null,
  view: "board",
  search: "",
  phase: "",
  paused: false,
  countdown: 10,
  selectedId: null,
  selectedCompanions: new Set(),
  copied: false,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function ticketById(id) {
  return state.data?.tickets.find(t => t.id === id) || null;
}

function filteredTickets() {
  if (!state.data) return [];
  const q = state.search.trim().toLowerCase();
  return state.data.tickets.filter(t => {
    if (state.phase && t.phase !== state.phase) return false;
    if (!q) return true;
    return (
      t.id.toLowerCase().includes(q) ||
      t.title.toLowerCase().includes(q) ||
      t.owner.toLowerCase().includes(q) ||
      (t.branch || "").toLowerCase().includes(q) ||
      t.phase.toLowerCase().includes(q)
    );
  });
}

function renderSummary() {
  const c = state.data.counts;
  const pct = c.total ? Math.round((c.DONE / c.total) * 100) : 0;
  document.getElementById("summary-strip").innerHTML = `
    <div class="stat-card">
      <div class="stat-label">Overall Progress</div>
      <div class="stat-val">${c.DONE} / ${c.total} (${pct}%)</div>
      <div class="meter"><div class="meter-fill" style="width:${pct}%"></div></div>
    </div>
    <div class="stat-card"><div class="stat-label">Ready Now</div><div class="stat-val" style="color:var(--ready)">${c.READY}</div></div>
    <div class="stat-card"><div class="stat-label">In Progress</div><div class="stat-val" style="color:var(--progress)">${c.IN_PROGRESS}</div></div>
    <div class="stat-card"><div class="stat-label">Waiting Deps</div><div class="stat-val" style="color:var(--waiting)">${c.WAITING}</div></div>
    <div class="stat-card"><div class="stat-label">Blocked</div><div class="stat-val" style="color:var(--blocked)">${c.BLOCKED}</div></div>
    <div class="stat-card"><div class="stat-label">Done</div><div class="stat-val" style="color:var(--done)">${c.DONE}</div></div>
  `;
}

function renderWarnings() {
  const w = state.data.warnings || [];
  const el = document.getElementById("warnings-container");
  if (!w.length) { el.innerHTML = ""; return; }
  el.innerHTML = `
    <details class="warnings-box">
      <summary>${w.length} Ticket Health Warning(s) detected</summary>
      <ul>${w.map(item => `<li>${esc(item)}</li>`).join("")}</ul>
    </details>
  `;
}

function renderCard(t) {
  const pct = t.criteria_total ? Math.round((t.criteria_done / t.criteria_total) * 100) : 0;
  const depsBadge = t.depends.length ? `<span class="chip">deps: ${t.depends.length}</span>` : "";
  const critBadge = t.criteria_total ? `<span class="chip">${t.criteria_done}/${t.criteria_total} (${pct}%)</span>` : "";
  return `
    <article class="card" data-tid="${esc(t.id)}">
      <div class="card-top">
        <span class="tid">${esc(t.id)}</span>
        <span class="pill pill-${esc(t.board_column)}">${esc(t.board_column)}</span>
      </div>
      <div class="card-title">${esc(t.title)}</div>
      <div class="card-meta">
        <span class="chip">${esc(t.phase)}</span>
        ${critBadge}
        ${depsBadge}
      </div>
    </article>
  `;
}

function renderMainView() {
  const list = filteredTickets();
  const root = document.getElementById("main-view");
  if (state.view === "board") {
    const cols = [
      { key: "READY", label: "Ready" },
      { key: "IN_PROGRESS", label: "In Progress" },
      { key: "WAITING", label: "Waiting Deps" },
      { key: "BLOCKED", label: "Blocked" },
      { key: "DONE", label: "Done" },
    ];
    root.innerHTML = `<div class="board">${cols.map(col => {
      const items = list.filter(t => t.board_column === col.key);
      return `
        <section class="col">
          <div class="col-head"><span>${col.label}</span><span class="col-count">${items.length}</span></div>
          <div class="cards">${items.map(renderCard).join("")}</div>
        </section>
      `;
    }).join("")}</div>`;
  } else {
    const phases = state.data.phases.filter(p => !state.phase || p === state.phase);
    root.innerHTML = `<div class="roadmap">${phases.map(phase => {
      const items = list.filter(t => t.phase === phase);
      if (!items.length) return "";
      const done = items.filter(t => t.status === "DONE").length;
      const pct = Math.round((done / items.length) * 100);
      return `
        <section class="phase-card">
          <div class="phase-head">
            <h3 class="phase-title">${esc(phase)}</h3>
            <span class="chip">${done}/${items.length} DONE (${pct}%)</span>
          </div>
          <div class="meter"><div class="meter-fill" style="width:${pct}%"></div></div>
          <div class="phase-grid">${items.map(renderCard).join("")}</div>
        </section>
      `;
    }).join("")}</div>`;
  }
  root.querySelectorAll(".card[data-tid]").forEach(el => {
    el.addEventListener("click", () => openDrawer(el.dataset.tid));
  });
}

function buildSessionPrompt(primary) {
  const companions = Array.from(state.selectedCompanions)
    .map(id => ticketById(id))
    .filter(Boolean);
  const allTargets = [primary, ...companions];
  const agentsLine = state.data.has_agents_md
    ? "1. Baca `AGENTS.md` terlebih dahulu (jangan baca semua file di `tickets/` atau `tickets/README.md`; cukup baca tiket target di bawah).\n"
    : "1. Jangan memindai semua file di `tickets/` atau `tickets/README.md`; langsung baca file tiket target di bawah.\n";

  const ticketBlocks = allTargets.map((t, idx) => {
    const unchecked = t.unchecked_criteria.length
      ? t.unchecked_criteria.map(c => `   - [ ] ${c}`).join("\n")
      : "   (Semua acceptance criteria sudah tercentang atau belum didefinisikan)";
    const branchMeta = t.branch ? `, Branch: \`${t.branch}\`` : "";
    const ownerMeta = t.owner && t.owner !== "unassigned" ? `, Owner: ${t.owner}` : "";
    const depsNote = t.blocked_by.length
      ? `   - PERHATIAN: Dependency belum DONE: ${t.blocked_by.join(", ")}\n`
      : "";
    const handoffNote = t.handoff
      ? `   - Handoff terakhir:\n     ${t.handoff.replace(/\n/g, "\n     ")}\n`
      : "";
    return `${idx + 1}. **${t.id}** — ${t.title} (\`${t.path}\`, Status: ${t.status}${branchMeta}${ownerMeta})\n${depsNote}${handoffNote}   - Sisa acceptance criteria:\n${unchecked}`;
  }).join("\n\n");

  const modeNote = companions.length
    ? `Kerjakan tiket berikut secara berurutan dalam satu sesi (${allTargets.length} tiket; hentikan lebih awal dan tulis handoff jika konteks sesi mulai penuh):`
    : `Lanjutkan pengerjaan tiket berikut dalam satu sesi:`;

  return `Lanjutkan pekerjaan di repository \`${state.data.repo_root}\`.

${agentsLine}2. ${modeNote}

${ticketBlocks}

Aturan eksekusi:
- Sebelum mulai di tim multi-device/multi-agent, jalankan \`git fetch\` dan pastikan branch tiket belum diklaim di remote atau dipakai worktree lain. Jika sesi ini sudah berada di worktree khusus tiket, tetap bekerja di folder worktree tersebut; jika di repo utama, checkout/buat branch tiket yang tercantum.
- Baca file tiket target lengkapnya sebelum mengubah kode, lalu ubah \`Status: IN_PROGRESS\` dan isi \`Owner\` (di tim multi-orang/multi-device, sinkronkan klaim tiket ke remote sesuai konvensi tim agar device lain tidak mengambil tiket yang sama).
- Jaga cakupan sesuai Scope & boundary (\`Allowed paths\` dan \`Do not touch\`) di tiket; jangan mengubah file di luar kebutuhan tiket.
- Jalankan verifikasi yang relevan sesuai proyek dan catat hasil aktual di bagian Verification.
- Tandai \`Status: DONE\` hanya jika semua acceptance criteria tercentang dan terverifikasi. Jika belum selesai, pertahankan \`IN_PROGRESS\` dan tulis \`Handoff\` yang ringkas (pointer file/simbol, keputusan, dan 1 langkah berikutnya).
- Jangan push kode fitur atau edit \`tickets/README.md\` secara manual kecuali diminta eksplisit.`;
}

function renderDrawer() {
  const backdrop = document.getElementById("drawer-backdrop");
  const drawer = document.getElementById("drawer");
  if (!state.selectedId) {
    backdrop.classList.remove("open");
    return;
  }
  const t = ticketById(state.selectedId);
  if (!t) {
    state.selectedId = null;
    backdrop.classList.remove("open");
    return;
  }
  backdrop.classList.add("open");

  const renderCompanionList = (title, items) => {
    if (!items.length) return "";
    return `
      <div class="companion-group">
        <div class="companion-label">${esc(title)}</div>
        ${items.map(c => {
          const checked = state.selectedCompanions.has(c.id) ? "checked" : "";
          return `
            <label class="companion-item">
              <input type="checkbox" class="comp-cb" value="${esc(c.id)}" ${checked} />
              <span><strong>${esc(c.id)}</strong> — ${esc(c.title)} <span style="color:var(--muted)">(${esc(c.reason)})</span></span>
            </label>
          `;
        }).join("")}
      </div>
    `;
  };

  const depsHtml = t.depends.length
    ? t.depends.map(d => `<button class="dep-btn" data-jump="${esc(d)}">${esc(d)}</button>`).join(" ")
    : '<span style="color:var(--muted)">none</span>';
  const unblocksHtml = t.unblocks.length
    ? t.unblocks.map(u => `<button class="dep-btn" data-jump="${esc(u)}">${esc(u)}</button>`).join(" ")
    : '<span style="color:var(--muted)">none</span>';

  const promptText = buildSessionPrompt(t);

  drawer.innerHTML = `
    <div class="drawer-head">
      <div>
        <span class="pill pill-${esc(t.board_column)}">${esc(t.board_column)}</span>
        <h2>${esc(t.id)} — ${esc(t.title)}</h2>
        <div class="repo-path">${esc(t.path)}</div>
      </div>
      <button class="btn" id="close-drawer">Close</button>
    </div>

    <div class="meta-grid">
      <div><strong>Status</strong><br/>${esc(t.status)}</div>
      <div><strong>Phase</strong><br/>${esc(t.phase)}</div>
      <div><strong>Owner</strong><br/>${esc(t.owner)}</div>
      <div><strong>Branch</strong><br/>${esc(t.branch || "-")}</div>
      <div><strong>Updated</strong><br/>${esc(t.updated || "-")}</div>
      <div><strong>Depends</strong><br/>${depsHtml}</div>
      <div><strong>Unblocks</strong><br/>${unblocksHtml}</div>
    </div>

    <div class="prompt-box">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <h3>Copy Prompt untuk Sesi Baru AI</h3>
        <button class="btn btn-primary" id="copy-prompt-btn">${state.copied ? "Copied!" : "Copy Prompt"}</button>
      </div>
      ${renderCompanionList("Saran: Langsung terbuka setelah tiket ini selesai", t.companions.unblocked_next)}
      ${renderCompanionList("Saran: Tiket READY lain di Phase yang sama", t.companions.same_phase_ready)}
      ${renderCompanionList("Saran: Tiket READY lain", t.companions.other_ready)}
      <textarea class="prompt-preview" readonly id="prompt-textarea">${esc(promptText)}</textarea>
    </div>

    ${t.sections.map(s => `
      <div class="sec-block">
        <h4>${esc(s.heading)}</h4>
        <div class="sec-body">${esc(s.body)}</div>
      </div>
    `).join("")}
  `;

  drawer.querySelector("#close-drawer").addEventListener("click", closeDrawer);
  drawer.querySelectorAll("[data-jump]").forEach(btn => {
    btn.addEventListener("click", () => openDrawer(btn.dataset.jump));
  });
  drawer.querySelectorAll(".comp-cb").forEach(cb => {
    cb.addEventListener("change", () => {
      if (cb.checked) state.selectedCompanions.add(cb.value);
      else state.selectedCompanions.delete(cb.value);
      state.copied = false;
      drawer.querySelector("#prompt-textarea").value = buildSessionPrompt(t);
    });
  });
  drawer.querySelector("#copy-prompt-btn").addEventListener("click", async () => {
    const text = drawer.querySelector("#prompt-textarea").value;
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = drawer.querySelector("#prompt-textarea");
      ta.select();
      document.execCommand("copy");
    }
    state.copied = true;
    const btn = drawer.querySelector("#copy-prompt-btn");
    btn.textContent = "Copied!";
    setTimeout(() => { state.copied = false; if (btn) btn.textContent = "Copy Prompt"; }, 2000);
  });
}

function openDrawer(tid) {
  if (state.selectedId !== tid) {
    state.selectedId = tid;
    state.selectedCompanions = new Set();
    state.copied = false;
  }
  renderDrawer();
}

function closeDrawer() {
  state.selectedId = null;
  state.selectedCompanions = new Set();
  renderDrawer();
}

function syncPhaseDropdown() {
  const sel = document.getElementById("phase-filter");
  const prev = state.phase;
  sel.innerHTML = `<option value="">All Phases</option>` +
    state.data.phases.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join("");
  sel.value = state.data.phases.includes(prev) ? prev : "";
  state.phase = sel.value;
}

async function fetchTickets(force = false) {
  try {
    const res = await fetch("/api/tickets", { cache: "no-store" });
    if (!res.ok) return;
    const payload = await res.json();
    if (!force && payload.hash === state.lastHash) return;
    state.lastHash = payload.hash;
    state.data = payload;

    document.getElementById("project-name").textContent = `${payload.project_name} — Tickets`;
    document.getElementById("repo-path").textContent = payload.repo_root;
    syncPhaseDropdown();
    renderSummary();
    renderWarnings();
    renderMainView();
    if (state.selectedId) renderDrawer();
  } catch (err) {
    console.error("Failed to fetch tickets:", err);
  }
}

document.getElementById("search-input").addEventListener("input", e => {
  state.search = e.target.value;
  renderMainView();
});
document.getElementById("phase-filter").addEventListener("change", e => {
  state.phase = e.target.value;
  renderMainView();
});
document.getElementById("view-board").addEventListener("click", () => {
  state.view = "board";
  document.getElementById("view-board").classList.add("active");
  document.getElementById("view-roadmap").classList.remove("active");
  renderMainView();
});
document.getElementById("view-roadmap").addEventListener("click", () => {
  state.view = "roadmap";
  document.getElementById("view-roadmap").classList.add("active");
  document.getElementById("view-board").classList.remove("active");
  renderMainView();
});
document.getElementById("toggle-pause").addEventListener("click", e => {
  state.paused = !state.paused;
  e.target.textContent = state.paused ? "Resume" : "Pause";
  document.getElementById("pulse-dot").classList.toggle("paused", state.paused);
  document.getElementById("countdown-text").textContent = state.paused ? "paused" : `${state.countdown}s`;
});
document.getElementById("refresh-now").addEventListener("click", () => {
  state.countdown = 10;
  fetchTickets(true);
});
document.getElementById("drawer-backdrop").addEventListener("click", e => {
  if (e.target.id === "drawer-backdrop") closeDrawer();
});

fetchTickets(true);
setInterval(() => {
  if (state.paused) return;
  state.countdown -= 1;
  if (state.countdown <= 0) {
    state.countdown = 10;
    fetchTickets(false);
  }
  document.getElementById("countdown-text").textContent = `${state.countdown}s`;
}, 1000);
</script>
</body>
</html>
"""


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_handler(target_dir: Path) -> type[BaseHTTPRequestHandler]:
    class TicketBoardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return  # Keep terminal output quiet

        def _send_bytes(self, status: HTTPStatus, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in {"/", "/index.html"}:
                self._send_bytes(
                    HTTPStatus.OK,
                    "text/html; charset=utf-8",
                    HTML_PAGE.encode("utf-8"),
                )
            elif path == "/api/tickets":
                try:
                    data = load_board_data(target_dir)
                    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                    self._send_bytes(HTTPStatus.OK, "application/json; charset=utf-8", body)
                except Exception as exc:
                    err = json.dumps({"error": str(exc)}).encode("utf-8")
                    self._send_bytes(HTTPStatus.INTERNAL_SERVER_ERROR, "application/json; charset=utf-8", err)
            elif path == "/health":
                self._send_bytes(HTTPStatus.OK, "application/json; charset=utf-8", b'{"ok":true}')
            else:
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found")

    return TicketBoardHandler


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir",
        default=".",
        help="Target project root or tickets/ directory (default: current directory)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Local HTTP port (default: 8765, use 0 for ephemeral)",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not automatically open the browser",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate tickets and print summary/warnings without starting the server",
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

    if args.validate:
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

    handler = make_handler(target)
    with ReusableTCPServer(("127.0.0.1", args.port), handler) as httpd:
        bound_port = httpd.server_address[1]
        url = f"http://127.0.0.1:{bound_port}/"
        print(f"Lumi/Kickoff Ticket Board (read-only, 10s auto-refresh)")
        print(f"Project : {payload['project_name']} ({payload['repo_root']})")
        print(f"URL     : {url}")
        print("Press Ctrl+C to stop.")
        if not args.no_open:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
