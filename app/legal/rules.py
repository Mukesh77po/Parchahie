"""Deterministic legal rules for Parchahi.

The IT Rules 2026 claims below are deliberately marked VERIFY.  They are not
presented as confirmed law, and no rule number is invented: the placeholder
"Rule [VERIFY]" is used until a human checks the source.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from .. import config

# The single source of truth for every citation and disclaimer in the product.
CITATIONS: dict[str, dict[str, str]] = {
    "IT_ACT_66E": {
        "text": (
            "Information Technology Act, 2000, Section 66E: privacy violation "
            "by capturing, publishing, or transmitting a private area image."
        ),
        "status": "OK",
    },
    "IT_ACT_66C": {
        "text": (
            "Information Technology Act, 2000, Section 66C: identity theft "
            "using another person's electronic signature, password, or unique "
            "identification feature."
        ),
        "status": "OK",
    },
    "IT_ACT_66D": {
        "text": (
            "Information Technology Act, 2000, Section 66D: cheating by "
            "personation by means of a computer resource or communication device."
        ),
        "status": "OK",
    },
    "IT_ACT_67": {
        "text": (
            "Information Technology Act, 2000, Section 67: publishing or "
            "transmitting obscene material in electronic form."
        ),
        "status": "OK",
    },
    "IT_ACT_67A": {
        "text": (
            "Information Technology Act, 2000, Section 67A: publishing or "
            "transmitting sexually explicit material in electronic form."
        ),
        "status": "OK",
    },
    "IT_RULES_2026_NCII_2H": {
        "text": (
            "IT Rules 2026, Rule [VERIFY]: 2-hour removal deadline for "
            "non-consensual intimate imagery and deepfake content. This is a "
            "claim to verify."
        ),
        "status": "VERIFY",
    },
    "IT_RULES_2026_OTHER_SYNTHETIC_3H": {
        "text": (
            "IT Rules 2026, Rule [VERIFY]: 3-hour removal deadline for other "
            "unlawful synthetic content. This is a claim to verify."
        ),
        "status": "VERIFY",
    },
    "IT_RULES_2026_LABELLING": {
        "text": (
            "IT Rules 2026, Rule [VERIFY]: labelling duty for synthetic media. "
            "This is a claim to verify."
        ),
        "status": "VERIFY",
    },
    "ESCALATION": {
        "text": (
            "Escalation: report to cybercrime.gov.in or call the national cyber "
            "helpline on 1930."
        ),
        "status": "OK",
    },
    "DISCLAIMER": {
        "text": "Generated draft — not legal advice.",
        "status": "OK",
    },
}


def _score_meets(score: Any, threshold: float) -> bool:
    """Return True only for a present score at or above the threshold."""
    return score is not None and float(score) >= float(threshold)


def pick_deadline(case: dict[str, Any]) -> timedelta:
    """Return the enforcement deadline for this case.

    Two hours applies to intimate/NCII content or when either detector signal
    crosses its configured threshold.  Missing/None scores do not count.
    The input dictionary is never modified.
    """
    intimate = bool(case.get("intimate", False))
    nsfw_high = _score_meets(case.get("nsfw_score"), config.NSFW_THRESHOLD)
    fake_high = _score_meets(case.get("fake_score"), config.FAKE_THRESHOLD)

    if intimate or nsfw_high or fake_high:
        return timedelta(hours=2)
    return timedelta(hours=3)


def labelling_ground(case: dict[str, Any]) -> bool:
    """The labelling ground is available when no synthetic-media label exists."""
    return not bool(case.get("label_present", False))
