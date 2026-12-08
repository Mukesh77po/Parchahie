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

from .. import config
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


DRAFT_MARKER = "DRAFT \u2014 NOT LEGAL ADVICE \u2014 NOT FILED"
DEFAULT_COMPLAINANT = "[COMPLAINANT NAME]"
MAX_COMPLAINANT_LENGTH = 120


def clean_complainant(value: Any) -> str:
    """A safe single-line name, or the placeholder when none is supplied."""
    if not isinstance(value, str):
        return DEFAULT_COMPLAINANT
    name = " ".join(value.split())[:MAX_COMPLAINANT_LENGTH].strip()
    return name or DEFAULT_COMPLAINANT

# The intermediary that has to receive the notice. Kept as a plain map so the
# notice never invents a company name for an unknown platform.
_PLATFORM_NAMES = {
    "instagram": "Meta Platforms, Inc. (Instagram)",
    "facebook": "Meta Platforms, Inc. (Facebook)",
    "x": "X Corp.",
    "twitter": "X Corp.",
    "reddit": "Reddit, Inc.",
    "youtube": "Google LLC (YouTube)",
}


def _platform_name(platform: Any) -> str:
    key = str(platform or "").strip().lower()
    return _PLATFORM_NAMES.get(key, str(platform or "the platform"))


def _human_datetime(value: Any) -> str:
    if not value:
        return "on receipt of this notice"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        stamp = value.astimezone(timezone.utc)
        return stamp.strftime("%d %B %Y, %H:%M UTC")
    return str(value)


def _meets(score: Any, threshold: float) -> bool:
    """True only for a present score at or above the threshold."""
    try:
        return score is not None and float(score) >= float(threshold)
    except (TypeError, ValueError):
        return False


def _signal_line(label: str, value: Any) -> str:
    if value is None:
        return f"{label}: not run"
    try:
        return f"{label}: {float(value):.2f}"
    except (TypeError, ValueError):
        return f"{label}: {value}"


def _blocks(
    case: dict[str, Any], complainant: str = DEFAULT_COMPLAINANT
) -> list[tuple[str, str]]:
    """The notice as ordered (kind, text) blocks.

    One structure feeds the on-screen draft, the HTML template and the PDF, so
    the three can never drift apart.
    """
    deadline = rules.pick_deadline(case)
    deadline_text = _format_deadline(deadline)
    due_at = _human_datetime(case.get("due_at"))
    platform = str(case.get("platform") or "the platform")
    platform_name = _platform_name(platform)
    intimate = bool(case.get("intimate", False))
    fake_high = _meets(case.get("fake_score"), config.FAKE_THRESHOLD)
    nsfw_high = _meets(case.get("nsfw_score"), config.NSFW_THRESHOLD)
    label_present = bool(case.get("label_present", False))

    blocks: list[tuple[str, str]] = []

    blocks.append(("p", f"Reference: Parchahi/{case.get('id', 'unknown')}"))
    blocks.append(
        ("p", f"Drafted: {_human_datetime(datetime.now(timezone.utc))}")
    )
    blocks.append(
        (
            "p",
            f"Case: {case.get('id', 'unknown')} | Platform: {platform} | "
            f"State: {case.get('state', 'found')}",
        )
    )

    blocks.append(("h", "From"))
    blocks.append(
        (
            "p",
            complainant
            + "\n[POSTAL ADDRESS]\n[EMAIL] | [PHONE]",
        )
    )

    blocks.append(("h", "To"))
    blocks.append(
        (
            "p",
            "The Grievance Officer\n"
            f"{platform_name}\n"
            "[INTERMEDIARY ADDRESS IN INDIA]",
        )
    )

    blocks.append(("h", "Subject"))
    blocks.append(
        (
            "p",
            "Request to remove or disable access to unlawful content under "
            "Section 79(3) of the Information Technology Act, 2000 read with "
            "Rule 3(1)(b) of the Information Technology (Intermediary "
            "Guidelines and Digital Media Ethics Code) Rules, 2021.",
        )
    )

    blocks.append(("h", "1. The complainant"))
    blocks.append(
        (
            "p",
            f"I, {complainant}, am the individual depicted in the "
            "material identified in paragraph 2, and I give this notice in my "
            "own capacity. If this notice is sent by a lawyer or other "
            "representative, state the authority and enclose proof of it.",
        )
    )
    if intimate:
        blocks.append(
            (
                "p",
                "The material was published and transmitted without my "
                "consent. I have not authorised its creation, publication or "
                "further transmission.",
            )
        )
    else:
        blocks.append(
            (
                "p",
                "The material presents my identifiable face or likeness in a "
                "manner I have not authorised, and in a context I did not "
                "consent to.",
            )
        )

    blocks.append(("h", "2. The material complained of"))
    blocks.append(("p", f"URL: {case.get('post_url', 'not provided')}"))
    blocks.append(("p", f"Platform: {platform}"))
    blocks.append(
        (
            "p",
            f"First recorded by this tool: {_human_datetime(case.get('created_at'))}",
        )
    )
    blocks.append(
        (
            "p",
            "The URL above is the only locator this notice relies on. The "
            "complainant has not fetched, copied or stored the material.",
        )
    )

    blocks.append(("h", "3. Grounds"))
    ground = 0

    ground += 1
    blocks.append(
        (
            "p",
            f"3.{ground} Privacy. Article 21 of the Constitution protects "
            "privacy as a fundamental right (K. S. Puttaswamy v. Union of "
            "India, 2017). Section 66E of the Information Technology Act, "
            "2000 punishes capturing, publishing or transmitting the image of "
            "a private area without consent. Publishing the material intrudes "
            "on the privacy of the individual depicted.",
        )
    )
    if intimate or nsfw_high:
        ground += 1
        blocks.append(
            (
                "p",
                f"3.{ground} Obscenity. Sections 67 and 67A of the "
                "Information Technology Act, 2000 prohibit publishing or "
                "transmitting obscene and sexually explicit material in "
                "electronic form.",
            )
        )
    if fake_high or not intimate:
        ground += 1
        blocks.append(
            (
                "p",
                f"3.{ground} Impersonation. Sections 66C and 66D of the "
                "Information Technology Act, 2000 address identity theft and "
                "cheating by personation. Rule 3(1)(b)(vii) of the 2021 Rules "
                "requires an intermediary to make reasonable efforts to "
                "ensure that users do not host content that impersonates "
                "another person.",
            )
        )

    ground += 1
    blocks.append(
        (
            "p",
            f"3.{ground} Due diligence. Rule 3(1)(b)(ii) of the 2021 Rules "
            "covers content that is grossly harmful, obscene or invasive of "
            "another person's privacy. Rule 3(1)(b)(v) covers deceptive or "
            "misleading information, which is how a synthetic likeness is "
            "presented when it is published without a label.",
        )
    )
    ground += 1
    blocks.append(
        (
            "p",
            f"3.{ground} Safe harbour. Section 79(3) of the Information "
            "Technology Act, 2000, read with Rule 3(1)(b) of the 2021 Rules, "
            "conditions the intermediary's safe harbour on due diligence and "
            "on prompt removal of unlawful material once it has actual "
            "knowledge.",
        )
    )
    ground += 1
    if rules.labelling_ground(case):
        blocks.append(
            (
                "p",
                f"3.{ground} Labelling. No synthetic-media label was present "
                "on the reported post. The labelling ground is recorded for "
                "review.",
            )
        )
    else:
        blocks.append(
            (
                "p",
                f"3.{ground} Labelling. A synthetic-media label was reported "
                "as present. Whether that label is compliant remains subject "
                "to verification.",
            )
        )

    blocks.append(("h", "4. Automated signals, not proof"))
    blocks.append(
        (
            "p",
            _signal_line("Face similarity to the enrolled face print", case.get("face_score")),
        )
    )
    blocks.append(
        ("p", _signal_line("Synthetic-media score", case.get("fake_score")))
    )
    blocks.append(
        ("p", _signal_line("Explicit-content score", case.get("nsfw_score")))
    )
    blocks.append(
        (
            "p",
            "Synthetic-media label on the post: "
            + ("present" if label_present else "not present"),
        )
    )
    blocks.append(
        (
            "p",
            "These figures are model outputs, not findings of fact. They are "
            "included for transparency and are not relied on as proof. The "
            "intermediary is asked to make its own determination.",
        )
    )

    blocks.append(("h", "5. What I request"))
    if case.get("due_at"):
        clock_sentence = (
            "The tool computes a requested removal time of " + due_at + "."
        )
    else:
        clock_sentence = (
            "The enforcement clock has not started yet; it starts when this "
            "notice is sent."
        )
    blocks.append(
        (
            "p",
            "5.1 Remove or disable access to the material identified in "
            f"paragraph 2 within {deadline_text}. {clock_sentence}",
        )
    )
    blocks.append(
        (
            "p",
            "5.2 Acknowledge this complaint within 24 hours and provide a "
            "complaint or ticket reference, and dispose of it within 15 days, "
            "as Rule 3(2)(a) of the 2021 Rules requires.",
        )
    )
    blocks.append(
        (
            "p",
            "5.3 Preserve the material, together with the associated records, "
            "for 180 days as required by Rule 3(1)(j) of the 2021 Rules.",
        )
    )
    blocks.append(
        (
            "p",
            "5.4 Preserve uploader identifiers (account, IP and device "
            "information) and make them available to a lawful law-enforcement "
            "request.",
        )
    )
    blocks.append(
        ("p", "5.5 Confirm in writing the action taken on this notice.")
    )

    blocks.append(("h", "6. Deadline and escalation"))
    blocks.append(
        (
            "p",
            f"The removal requested in this notice is {deadline_text}. The "
            "IT Rules 2026 are cited in this draft as Rule [VERIFY]; that "
            "citation is a claim to verify and not confirmed law.",
        )
    )
    blocks.append(
        (
            "p",
            "If no action is taken, the next steps are a complaint on "
            "cybercrime.gov.in or a call to the national cyber helpline on "
            "1930, and an application to a court of competent jurisdiction "
            "for an order under Section 79(3) of the Information Technology "
            "Act, 2000.",
        )
    )

    blocks.append(("h", "7. Declaration"))
    blocks.append(
        (
            "p",
            "I declare that (a) I am the person depicted in the material or "
            "an authorised representative of that person; (b) the information "
            "in this notice is true to the best of my knowledge; (c) I have "
            "not consented to the publication complained of; and (d) I "
            "understand that this is a draft generated by a tool, not legal "
            "advice, and that nothing has been filed.",
        )
    )

    blocks.append(("h", "Annexure A - citations and verification status"))
    for key, citation in rules.CITATIONS.items():
        if key == "DISCLAIMER":
            continue
        blocks.append(("p", f"[{citation['status']}] {citation['text']}"))

    blocks.append(("h", "Signature"))
    blocks.append(
        (
            "p",
            complainant
            + "\nPlace: [PLACE] | Date: [DATE]\n\n"
            + rules.CITATIONS["DISCLAIMER"]["text"],
        )
    )
    return blocks


def formatted_deadline(case: dict[str, Any]) -> str:
    """The requested removal window for this case, e.g. ``2 hours``."""
    return _format_deadline(rules.pick_deadline(case))


def render_notice_text(
    case: dict[str, Any], complainant: str = DEFAULT_COMPLAINANT
) -> str:
    """The draft as plain text, for the screen and for the PDF."""
    lines: list[str] = [DRAFT_MARKER, ""]
    for kind, value in _blocks(case, complainant):
        if kind == "h":
            lines.append("")
            lines.append(value.upper())
        else:
            for chunk_line in value.split("\n"):
                lines.append(chunk_line)
    return "\n".join(lines).strip() + "\n"


def render_notice(
    case: dict[str, Any], complainant: str = DEFAULT_COMPLAINANT
) -> str:
    """Render the deterministic HTML draft from templates/notice.html."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")

    blocks = _blocks(case, complainant)
    head_lines = [
        value for kind, value in blocks[:3] if kind == "p"
    ]
    meta_html = "<br>".join(html_lib.escape(line) for line in head_lines)

    body_parts: list[str] = []
    index = 3
    while index < len(blocks):
        kind, value = blocks[index]
        if kind == "h":
            body_parts.append(f"<h2>{html_lib.escape(value)}</h2>")
        else:
            body_parts.append(
                f'<p class="block">{html_lib.escape(value)}</p>'
            )
        index += 1

    values = {
        "case_id": html_lib.escape(str(case.get("id", "unknown"))),
        "draft_marker": html_lib.escape(DRAFT_MARKER),
        "meta_html": meta_html,
        "body_html": "\n".join(body_parts),
        "disclaimer": html_lib.escape(rules.CITATIONS["DISCLAIMER"]["text"]),
    }
    return string.Template(template).substitute(values)


def _notice_text_lines(
    case: dict[str, Any], complainant: str = DEFAULT_COMPLAINANT
) -> list[str]:
    """PDF lines: headings keep the ``## `` prefix used by the PDF renderer."""
    kind_by_text = {
        value: kind for kind, value in _blocks(case) if kind == "h"
    }
    lines: list[str] = []
    for raw in render_notice_text(case, complainant).splitlines():
        line = raw.rstrip()
        if not line:
            lines.append("")
            continue
        if line in {value.upper() for value in kind_by_text}:
            lines.append(f"## {line}")
        else:
            lines.append(line)
    return lines


def render_notice_pdf(
    case: dict[str, Any],
    path: str | Path,
    complainant: str = DEFAULT_COMPLAINANT,
) -> Path:
    """Write the rendered notice as a PDF and return its path."""
    output = Path(path)
    build_pdf(
        "Draft removal notice",
        _notice_text_lines(case, complainant),
        path=output,
    )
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
