"""Small API-contract tests that do not need a running server."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app import config
from app.main import health
from app.models import CaseView, Confirm, Timewarp


def test_health_reflects_dry_run(monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", True)
    assert health() == {"ok": True, "dry_run": True}

    monkeypatch.setattr(config, "DRY_RUN", False)
    assert health() == {"ok": True, "dry_run": False}


def test_case_view_never_exposes_scores_or_hash():
    fields = set(CaseView.model_fields)
    assert "face_score" not in fields
    assert "fake_score" not in fields
    assert "nsfw_score" not in fields
    assert "pdq_hash" not in fields


def test_confirm_requires_both_answers():
    with pytest.raises(ValidationError):
        Confirm(is_me=True)  # type: ignore[call-arg]

    confirmed = Confirm(is_me=True, non_consensual=True)
    assert confirmed.is_me is True
    assert confirmed.non_consensual is True


def test_timewarp_total_seconds():
    assert Timewarp(hours=1, minutes=30, seconds=15).total_seconds == 5415
