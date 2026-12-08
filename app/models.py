"""Pydantic request/response models shared by the API routers.

CaseView intentionally omits face_score, fake_score, nsfw_score and pdq_hash.
Scores are internal signals; the API exposes only the enforcement state.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CaseState = Literal[
    "found",
    "confirmed",
    "noticed",
    "resolved",
    "escalated",
    "dismissed",
]


class Enroll(BaseModel):
    """Enrollment request/response payload (the image itself is multipart)."""

    name: str = Field(min_length=1, max_length=200)
    user_id: int | None = None
    created_at: datetime | None = None


class CaseView(BaseModel):
    """Public case shape: no detector scores and no perceptual hash."""

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: int
    user_id: int
    platform: str
    post_url: str
    cluster_id: str | None = None
    cluster_size: int = 1
    label_present: bool = False
    intimate: bool = False
    state: CaseState
    due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None


class Scan(BaseModel):
    """Result of one local-corpus scan."""

    user_id: int
    scanned: int = Field(default=0, ge=0)
    found: int = Field(default=0, ge=0)
    cases: list[CaseView] = Field(default_factory=list)


class Confirm(BaseModel):
    """The only answer pair that may confirm a case."""

    is_me: bool
    non_consensual: bool


class Notice(BaseModel):
    """Rendered draft notice returned to the Review screen."""

    case_id: int | None = None
    html: str = ""
    text: str = ""
    deadline_hours: float | None = None
    due_at: datetime | None = None


class Timewarp(BaseModel):
    """Demo-only clock movement; no real submission path is involved."""

    hours: float = Field(default=0, ge=0)
    minutes: float = Field(default=0, ge=0)
    seconds: float = Field(default=0, ge=0)

    @property
    def total_seconds(self) -> float:
        return self.hours * 3600 + self.minutes * 60 + self.seconds


class CaseSummary(BaseModel):
    """Shape returned by GET /cases/{user_id}: no scores or fingerprints."""

    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: int
    platform: str
    post_url: str
    state: CaseState
    matched: bool = True
    cluster_size: int = 1


class CitationView(BaseModel):
    text: str
    status: Literal["OK", "VERIFY"]


class ConfirmResult(BaseModel):
    state: CaseState


class NoticeResult(BaseModel):
    notice_pdf_url: str
    due_at: datetime
    citations: list[CitationView]


class NoticeRequest(BaseModel):
    name: str | None = None


class NoticeDraft(BaseModel):
    draft_text: str
    deadline: str
    deadline_hours: float
    due_at: datetime | None = None
    citations: list[CitationView]
    disclaimer: str


class TimewarpResult(BaseModel):
    state: CaseState
    checked_live: bool
