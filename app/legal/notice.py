"""Template-only notice rendering and an LLM-output integrity gate.

There is intentionally no LLM client in this module.  ``accept_llm`` exists so
the future drafting step cannot alter a citation, section number, deadline, or
the disclaimer without falling back to this deterministic template.
"""

from __future__ import annotations

import html as html_lib
import re
import string
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import rules
from .pdf import build_pdf

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "notice.html"

_SECTION_RE = re.compile(
    r"\b(?:section|sec\.?|§)\s*(\d{1,4}[a-z]?(?:\s*\([^)]{1,16}\))?)",
    re.IGNORECASE,
)
_RULE_RE = re.compile(
    r"\brule\s*(\[\s*verify\s*\]|\d{1,4}[a-z]?)(?![a-z0-9])",
    re.IGNORECASE,
)
_DEADLINE_RE = re.compile(
    r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:-\s*|\s*)"
    r"(hours?|hrs?|h|minutes?|mins?|m)(?![a-z])",
    re.IGNORECASE,
)
_ISO_DATETIME_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}"
    r"(?::\d{2}(?:\.\d+)?)?(?:z|[+-]\d{2}:?\d{2})?\b",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9-]+\.)+(?:gov|nic|in|org|com|net)\b", re.IGNORECASE
)
_ACT_RE = re.compile(
    r"\b(?:information technology act|it act|it rules)\b", re.IGNORECASE
)
_ACT_YEAR_RE = re.compile(
    r"\b(?:information technology act|it act|it rules)\s*,?\s*(\d{4})\b",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?<!\d)1930(?!\d)")
_STATUS_RE = re.compile(r"\b(?:ok|verify)\b", re.IGNORECASE)
_CITATION_WORD_RE = re.compile(
    r"\b(?:section|rule|information technology act|it act|it rules|"
    r"cybercrime\.gov\.in|helpline|1930)\b",
    re.IGNORECASE,
)


def _normalise(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text).replace("\u00a0", " ")).strip()


def _plain_text(text: Any) -> str:
    unescaped = html_lib.unescape(str(text))
    without_tags = re.sub(r"<[^>]*>", " ", unescaped)
    return _normalise(without_tags)


def _deadline_minutes(number: str, unit: str) -> int:
    value = float(number)
    if unit.casefold().startswith("m"):
        return int(round(value))
    return int(round(value * 60))


def _citation_sentences(plain: str) -> Counter[str]:
    sentences = re.split(r"(?<=[.!?])\s+", plain)
    found = [
        _normalise(sentence).casefold()
        for sentence in sentences
        if _CITATION_WORD_RE.search(sentence)
    ]
    return Counter(found)


def _fingerprint(text: Any) -> dict[str, Any]:
    plain = _plain_text(text)
    lower = plain.casefold()

    sections = Counter(
        _normalise(match).casefold() for match in _SECTION_RE.findall(plain)
    )
    rule_numbers = Counter(
        _normalise(match).casefold() for match in _RULE_RE.findall(plain)
    )
    deadlines = Counter(
        _deadline_minutes(number, unit)
        for number, unit in _DEADLINE_RE.findall(plain)
    )
    dates = Counter(
        _normalise(match).casefold() for match in _ISO_DATETIME_RE.findall(plain)
    )
    urls = Counter(
        _normalise(match).rstrip(".,;)").casefold()
        for match in _URL_RE.findall(plain)
    )
    domains = Counter(
        _normalise(match).casefold() for match in _DOMAIN_RE.findall(plain)
    )
    acts = Counter(
        _normalise(match).casefold() for match in _ACT_RE.findall(plain)
    )
    years = Counter(_ACT_YEAR_RE.findall(plain))
    phones = Counter(_PHONE_RE.findall(plain))
    statuses = Counter(
        _normalise(match).casefold() for match in _STATUS_RE.findall(plain)
    )

    disclaimer = _normalise(rules.CITATIONS["DISCLAIMER"]["text"]).casefold()
    disclaimer_count = lower.count(disclaimer) if disclaimer else 0

    return {
        "sections": sections,
        "rules": rule_numbers,
        "deadlines": deadlines,
        "dates": dates,
        "urls": urls,
        "domains": domains,
        "acts": acts,
        "years": years,
        "phones": phones,
        "statuses": statuses,
        "citation_sentences": _citation_sentences(plain),
        "disclaimer": disclaimer_count,
    }


def _format_deadline(deadline: Any) -> str:
    total_minutes = int(round(deadline.total_seconds() / 60))
    if total_minutes % 60 == 0:
        return f"{total_minutes // 60} hours"
    return f"{total_minutes / 60:g} hours"


def _format_datetime(value: Any) -> str:
    if value is None:
        return "not set"
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def render_notice(case: dict[str, Any]) -> str:
    """Render the deterministic HTML draft from templates/notice.html."""
    deadline = rules.pick_deadline(case)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")

    citation_items = []
    for key, citation in rules.CITATIONS.items():
        if key == "DISCLAIMER":
            continue
        citation_items.append(
            '<li><span class="status">'
            f'{html_lib.escape(citation["status"])}</span> '
            f'{html_lib.escape(citation["text"])}</li>'
        )

    if rules.labelling_ground(case):
        labelling = (
            "No synthetic-media label was present on the reported post. "
            "The labelling ground is therefore recorded for review."
        )
    else:
        labelling = (
            "A synthetic-media label was reported as present. Labelling "
            "compliance remains subject to verification."
        )

    values = {
        "case_id": html_lib.escape(str(case.get("id", "unknown"))),
        "platform": html_lib.escape(str(case.get("platform", "Unknown platform"))),
        "post_url": html_lib.escape(str(case.get("post_url", "not provided"))),
        "state": html_lib.escape(str(case.get("state", "found"))),
        "deadline": html_lib.escape(_format_deadline(deadline)),
        "due_at": html_lib.escape(_format_datetime(case.get("due_at"))),
        "citation_items": "\n".join(citation_items),
        "labelling": html_lib.escape(labelling),
        "disclaimer": html_lib.escape(rules.CITATIONS["DISCLAIMER"]["text"]),
    }
    return string.Template(template).substitute(values)


def _notice_text_lines(case: dict[str, Any]) -> list[str]:
    rendered = render_notice(case)
    rendered = re.sub(
        r"(?is)<(script|style|head|title)\b[^>]*>.*?</\1>", " ", rendered
    )
    rendered = re.sub(r"(?i)<br\s*/?>", "\n", rendered)
    rendered = re.sub(
        r"(?i)</(?:p|div|li|h[1-6]|tr|footer|main|section|header)>",
        "\n",
        rendered,
    )
    rendered = re.sub(r"<[^>]*>", " ", rendered)
    plain = html_lib.unescape(rendered)

    headings = {
        "Draft removal notice",
        "Legal grounds and citations",
        "Labelling",
    }
    lines: list[str] = []
    for raw in plain.splitlines():
        line = _normalise(raw)
        if not line:
            continue
        lines.append(f"## {line}" if line in headings else line)
    return lines


def render_notice_pdf(case: dict[str, Any], path: str | Path) -> Path:
    """Write the rendered notice as a PDF and return its path."""
    output = Path(path)
    build_pdf("Draft removal notice", _notice_text_lines(case), path=output)
    return output


def integrity_ok(template_text: str, candidate_text: str) -> bool:
    """Compare citations, section numbers, deadlines, and the disclaimer.

    Returns False if any extracted legal fact differs.  Whitespace and harmless
    markup changes are ignored; changed words in a citation sentence are not.
    """
    if not isinstance(template_text, str) or not isinstance(candidate_text, str):
        return False
    return _fingerprint(template_text) == _fingerprint(candidate_text)


def accept_llm(template_text: str, llm_text: str) -> str:
    """Return the LLM draft only when every legal fact is unchanged."""
    if integrity_ok(template_text, llm_text):
        return llm_text
    return template_text
