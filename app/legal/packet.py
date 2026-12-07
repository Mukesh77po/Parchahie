"""Evidence-packet rendering for escalated cases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import rules
from .pdf import build_pdf


def _payload(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("payload_json")
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {"raw": str(raw)}
    return value if isinstance(value, dict) else {"value": value}


def _event_line(event: dict[str, Any]) -> str:
    payload = _payload(event)
    details = ""
    if payload:
        details = " | " + json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return f"{event.get('created_at', '?')} | {event.get('kind', '?')}{details}"


def _recheck_result(events: list[dict[str, Any]]) -> str:
    for event in reversed(events):
        if event.get("kind") in {"escalated", "resolved"}:
            checked = _payload(event).get("checked_live")
            if checked is None:
                return f"{event.get('kind')} (live check not recorded)"
            return f"still_live={bool(checked)} -> {event.get('kind')}"
    return "not recorded"


def render_packet(
    case: dict[str, Any],
    events: list[dict[str, Any]],
    path: str | Path | None = None,
) -> bytes:
    """Render the escalated-case evidence packet to PDF bytes."""
    case_id = case.get("id", "unknown")
    noticed = next(
        (event for event in events if event.get("kind") == "noticed"), None
    )

    lines: list[str] = [
        "## Case summary",
        f"Case ID: {case_id}",
        f"Platform: {case.get('platform', 'unknown')}",
        f"Post URL: {case.get('post_url', 'unknown')}",
        f"State: {case.get('state', 'unknown')}",
        f"Cluster size: {case.get('cluster_size', 1)}",
        f"Synthetic-media label present: {bool(case.get('label_present'))}",
        "",
        "## Notice sent time and deadline",
        f"Notice sent: {noticed.get('created_at') if noticed else 'not recorded'}",
        f"Deadline: {case.get('due_at') or 'not recorded'}",
        "",
        "## Re-check result",
        _recheck_result(events),
        "",
        "## Timeline",
    ]

    if events:
        lines.extend(f"- {_event_line(event)}" for event in events)
    else:
        lines.append("- No events recorded.")

    lines.extend(["", "## Citations"])
    for citation in rules.CITATIONS.values():
        lines.append(f"[{citation['status']}] {citation['text']}")

    if rules.labelling_ground(case):
        lines.extend(
            [
                "",
                "## Missing-label ground",
                "No synthetic-media label was present on the reported post.",
            ]
        )

    lines.extend(
        [
            "",
            "## Disclaimer",
            rules.CITATIONS["DISCLAIMER"]["text"],
            "",
            "Not filed — a human must submit.",
        ]
    )

    return build_pdf(f"Evidence packet - case {case_id}", lines, path=path)
