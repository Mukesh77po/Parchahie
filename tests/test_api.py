"""API contract and end-to-end state tests for the B-owned case routes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from app import config, db, feed
from app.legal import rules
from app.main import app, health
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


def test_committed_web_shell_is_served():
    client = TestClient(app)
    index = client.get("/")
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/html")
    assert 'id="root"' in index.text
    assert "/assets/" in index.text

    asset_path = index.text.split('src="', 1)[1].split('"', 1)[0]
    asset = client.get(asset_path)
    assert asset.status_code == 200
    assert "javascript" in asset.headers["content-type"]


# ---------------------------------------------------------------------------
# Seeded API fixture
# ---------------------------------------------------------------------------


def _synthetic_image(path: Path) -> None:
    image = Image.new("RGB", (320, 240), (12, 30, 70))
    draw = ImageDraw.Draw(image)
    draw.rectangle([30, 30, 180, 150], fill=(230, 80, 60))
    draw.ellipse([150, 90, 290, 220], fill=(40, 200, 230))
    image.save(path, format="PNG")


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "netra.db")
    monkeypatch.setattr(config, "PDF_DIR", tmp_path / "pdfs")
    monkeypatch.setattr(config, "DRY_RUN", True)
    db.init_db()

    image_path = tmp_path / "post.png"
    _synthetic_image(image_path)
    original_bytes = image_path.read_bytes()

    posts: dict[str, dict] = {}

    def get_post(post_url: str):
        return posts.get(post_url)

    def still_live(post_url: str) -> bool:
        post = posts.get(post_url)
        return bool(post and post.get("still_live"))

    monkeypatch.setattr(feed, "get_post_by_url", get_post)
    monkeypatch.setattr(feed, "still_live", still_live)

    client = TestClient(app)
    user_id = db.create_user("Seeded User", b"\x00\x01\x02")

    def create_case(**overrides) -> int:
        values = {
            "user_id": user_id,
            "platform": "ExampleSocial",
            "post_url": f"https://example.test/post/{len(posts) + 1}",
            "face_score": 0.93,
            "pdq_hash": b"\xaa\xbb\xcc",
            "cluster_id": "cluster-1",
            "cluster_size": 2,
            "fake_score": None,
            "nsfw_score": None,
            "label_present": False,
            "intimate": True,
            "still_live": True,
        }
        values.update(overrides)
        posts[values["post_url"]] = {
            "image_path": image_path,
            "still_live": values.pop("still_live"),
        }
        return db.create_case(**values)

    return SimpleNamespace(
        client=client,
        user_id=user_id,
        create_case=create_case,
        image_path=image_path,
        original_bytes=original_bytes,
        posts=posts,
    )


def _to_noticed(api, case_id: int) -> None:
    confirm = api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )
    assert confirm.status_code == 200
    notice = api.client.post(f"/cases/{case_id}/notice", json={})
    assert notice.status_code == 200


# ---------------------------------------------------------------------------
# Required Part 2B tests
# ---------------------------------------------------------------------------


def test_notice_on_found_case_conflicts(api):
    case_id = api.create_case()
    response = api.client.post(f"/cases/{case_id}/notice", json={})
    assert response.status_code == 409


def test_timewarp_with_dry_run_false_is_forbidden(api, monkeypatch):
    case_id = api.create_case()
    monkeypatch.setattr(config, "DRY_RUN", False)
    response = api.client.post(f"/timewarp/{case_id}", json={})
    assert response.status_code == 403


def test_audit_trail_is_one_event_per_transition_in_order(api):
    case_id = api.create_case()
    _to_noticed(api, case_id)
    timewarp = api.client.post(f"/timewarp/{case_id}", json={})
    assert timewarp.status_code == 200

    response = api.client.get(f"/audit/{case_id}")
    assert response.status_code == 200
    kinds = [event["kind"] for event in response.json()]
    assert kinds == ["found", "confirmed", "noticed", "escalated"]


@pytest.mark.parametrize(
    ("is_me", "non_consensual"),
    [(False, True), (True, False), (False, False)],
)
def test_any_other_confirm_answer_dismisses_once(api, is_me, non_consensual):
    case_id = api.create_case()
    response = api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": is_me, "non_consensual": non_consensual},
    )
    assert response.status_code == 200
    assert response.json()["state"] == "dismissed"

    events = api.client.get(f"/audit/{case_id}").json()
    assert [event["kind"] for event in events] == ["found", "dismissed"]
    assert api.client.post(f"/cases/{case_id}/notice", json={}).status_code == 409
    assert api.client.get(f"/cases/{case_id}/packet").status_code == 409


def test_case_list_hides_scores_and_media_blur_until_confirmation(api):
    case_id = api.create_case()

    rows = api.client.get(f"/cases/{api.user_id}")
    assert rows.status_code == 200
    payload = rows.json()
    assert len(payload) == 1
    assert set(payload[0]) == {
        "id",
        "platform",
        "post_url",
        "state",
        "matched",
        "cluster_size",
    }
    for banned in ("face_score", "fake_score", "nsfw_score", "pdq_hash"):
        assert banned not in payload[0]

    before = api.client.get(f"/media/{case_id}")
    assert before.status_code == 200
    assert before.content != api.original_bytes
    assert before.headers["content-type"].startswith("image/png")

    confirm = api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )
    assert confirm.status_code == 200

    after = api.client.get(f"/media/{case_id}")
    assert after.status_code == 200
    assert after.content == api.original_bytes


# ---------------------------------------------------------------------------
# Notice, timewarp branches, packet
# ---------------------------------------------------------------------------


def test_notice_draft_is_readable_before_the_clock(api):
    case_id = api.create_case()

    early = api.client.get(f"/cases/{case_id}/notice_draft")
    assert early.status_code == 409

    confirm = api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )
    assert confirm.status_code == 200

    response = api.client.get(f"/cases/{case_id}/notice_draft")
    assert response.status_code == 200
    body = response.json()

    assert body["draft_text"].startswith("DRAFT")
    assert "[COMPLAINANT NAME]" in body["draft_text"]
    assert "Section 66E" in body["draft_text"]
    assert "Rule 3(1)(b)" in body["draft_text"]
    assert "cybercrime.gov.in" in body["draft_text"]
    assert "The enforcement clock has not started yet" in body["draft_text"]
    assert body["deadline"] == "2 hours"
    assert body["deadline_hours"] == 2
    assert body["due_at"] is None
    assert body["disclaimer"] == rules.CITATIONS["DISCLAIMER"]["text"]
    assert any(item["status"] == "VERIFY" for item in body["citations"])

    notice = api.client.post(f"/cases/{case_id}/notice", json={})
    assert notice.status_code == 200

    after = api.client.get(f"/cases/{case_id}/notice_draft").json()
    assert after["due_at"]
    assert "requested removal time of" in after["draft_text"]


def test_notice_draft_accepts_an_optional_name(api):
    case_id = api.create_case()
    api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )

    named = api.client.get(
        f"/cases/{case_id}/notice_draft", params={"name": "  Ananya   Demo  "}
    )
    assert named.status_code == 200
    body = named.json()
    assert "I, Ananya Demo, am the individual depicted" in body["draft_text"]
    assert "[COMPLAINANT NAME]" not in body["draft_text"]

    blank = api.client.get(
        f"/cases/{case_id}/notice_draft", params={"name": "   "}
    )
    assert "[COMPLAINANT NAME]" in blank.json()["draft_text"]

    notice = api.client.post(
        f"/cases/{case_id}/notice", json={"name": "Ananya Demo"}
    )
    assert notice.status_code == 200
    pdf = api.client.get(notice.json()["notice_pdf_url"])
    assert b"Ananya Demo" in pdf.content


def test_notice_response_citations_and_pdf(api):
    case_id = api.create_case()
    confirm = api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )
    assert confirm.status_code == 200

    response = api.client.post(f"/cases/{case_id}/notice", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["notice_pdf_url"] == f"/notice_pdf/{case_id}"
    assert body["due_at"]
    assert body["citations"]
    assert all(item["status"] in {"OK", "VERIFY"} for item in body["citations"])
    assert any(
        item["status"] == "VERIFY" and "Rule [VERIFY]" in item["text"]
        for item in body["citations"]
    )

    pdf = api.client.get(body["notice_pdf_url"])
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")
    assert b"Section 66E" in pdf.content
    assert b"Generated draft" in pdf.content
    assert (Path(config.PDF_DIR) / f"notice_{case_id}.pdf").is_file()

    case = db.get_case(case_id)
    assert case["state"] == "noticed"
    assert case["due_at"]


@pytest.mark.parametrize("still_live", [True, False])
def test_timewarp_branches_and_packet(api, still_live):
    case_id = api.create_case(still_live=still_live)
    _to_noticed(api, case_id)

    response = api.client.post(f"/timewarp/{case_id}", json={})
    assert response.status_code == 200
    expected_state = "escalated" if still_live else "resolved"
    assert response.json() == {
        "state": expected_state,
        "checked_live": still_live,
    }

    packet = api.client.get(f"/cases/{case_id}/packet")
    if still_live:
        assert packet.status_code == 200
        assert packet.headers["content-type"].startswith("application/pdf")
        assert packet.content.startswith(b"%PDF")
        assert b"Not filed" in packet.content
        assert b"Timeline" in packet.content
        assert b"VERIFY" in packet.content
        assert b"Missing-label" in packet.content
        assert b"Generated draft" in packet.content
    else:
        assert packet.status_code == 409


def test_timewarp_requires_noticed_state(api):
    case_id = api.create_case()
    response = api.client.post(f"/timewarp/{case_id}", json={})
    assert response.status_code == 409


def test_notice_and_packet_conflict_on_found_case(api):
    case_id = api.create_case()
    assert api.client.post(f"/cases/{case_id}/notice", json={}).status_code == 409
    assert api.client.get(f"/cases/{case_id}/packet").status_code == 409


def test_audit_is_ordered_and_unknown_case_is_404(api):
    case_id = api.create_case()
    api.client.post(
        f"/cases/{case_id}/confirm",
        json={"is_me": True, "non_consensual": True},
    )
    events = api.client.get(f"/audit/{case_id}").json()
    assert [event["kind"] for event in events] == ["found", "confirmed"]
    assert [event["id"] for event in events] == sorted(
        event["id"] for event in events
    )

    assert api.client.get("/audit/999999").status_code == 404
