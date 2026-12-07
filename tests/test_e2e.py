"""End-to-end: demo enroll -> demo load -> scan, entirely offline.

This is the assertion that the seeded corpus and the vision endpoints agree:
8 posts in, exactly 2 cases out, one of them a cluster of 2 reposts.
"""

from __future__ import annotations

import io
import socket
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PIL import Image

from app import config, db, face, feed

pytestmark = pytest.mark.skipif(
    not face.model_is_available(),
    reason="face weights missing (run scripts/prefetch_models.py)",
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "parchahi-e2e.db")
    monkeypatch.setattr(config, "PDF_DIR", tmp_path / "pdfs")
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def offline(monkeypatch):
    """Make every outbound socket fail, so a hidden network call shows up."""

    def blocked(*_args, **_kwargs):
        raise RuntimeError("network access is disabled in the offline demo test")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def enroll_demo_user(client) -> int:
    response = client.post("/demo/enroll", json={"name": "Ananya Demo"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["photos_stored"] == 0
    assert body["embedding_dim"] == 512
    return body["user_id"]


def test_demo_flow_yields_two_cases(client):
    user_id = enroll_demo_user(client)

    loaded = client.post("/demo/load", json={"user_id": user_id})
    assert loaded.status_code == 200, loaded.text
    assert loaded.json() == {"posts_loaded": 8}

    response = client.post("/scan", json={"user_id": user_id})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["scanned"] == 8
    assert body["new_cases"] == 2

    cases = db.list_cases(user_id)
    assert len(cases) == 2
    assert sorted(case["cluster_size"] for case in cases) == [1, 2]
    assert all(case["state"] == "found" for case in cases)

    # Only the enrolled face becomes a case; the other five posts do not.
    assert {case["post_url"] for case in cases} == {
        "https://example.invalid/p/post-01",
        "https://example.invalid/r/post-03",
    }

    # Exactly one event per case, and it is the creation event.
    for case in cases:
        events = db.list_events(case["id"])
        assert len(events) == 1
        assert events[0]["kind"] == "found"

    cluster = next(case for case in cases if case["cluster_size"] == 2)
    assert cluster["cluster_id"] == "cluster-post-01"
    assert cluster["post_url"] == "https://example.invalid/p/post-01"
    assert cluster["intimate"] is True
    assert cluster["label_present"] is False

    single = next(case for case in cases if case["cluster_size"] == 1)
    assert single["cluster_id"] == "cluster-post-03"
    assert single["intimate"] is True
    assert single["label_present"] is True


def test_scan_is_idempotent(client):
    user_id = enroll_demo_user(client)
    first = client.post("/scan", json={"user_id": user_id})
    assert first.json()["new_cases"] == 2

    second = client.post("/scan", json={"user_id": user_id})
    assert second.status_code == 200
    assert second.json() == {"new_cases": 0, "scanned": 8}
    assert len(db.list_cases(user_id)) == 2


def test_scan_requires_a_known_user(client):
    assert client.post("/scan", json={"user_id": 9999}).status_code == 404
    assert client.post("/demo/load", json={"user_id": 9999}).status_code == 404


def test_demo_load_is_dry_run_only(client, monkeypatch):
    from app import config

    user_id = enroll_demo_user(client)
    monkeypatch.setattr(config, "DRY_RUN", False)
    assert client.post("/demo/load", json={"user_id": user_id}).status_code == 403
    assert client.post("/demo/enroll", json={"name": "x"}).status_code == 403


def test_deleting_the_user_removes_their_cases(client):
    user_id = enroll_demo_user(client)
    client.post("/scan", json={"user_id": user_id})
    assert len(db.list_cases(user_id)) == 2

    assert client.delete(f"/enroll/{user_id}").status_code == 200
    assert db.list_cases(user_id) == []


def test_seed_script_reports_a_valid_corpus():
    import subprocess
    import sys

    root = Path(__file__).resolve().parent.parent
    completed = subprocess.run(
        [sys.executable, str(root / "app" / "demo" / "seed.py")],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "corpus is valid" in completed.stdout
    assert "posts            : 8" in completed.stdout


def test_full_offline_demo_under_90_seconds(client, offline, monkeypatch):
    """Enroll -> load -> scan -> confirm -> notice -> timewarp -> packet.

    This mirrors the 90-second stage demo exactly, with all sockets blocked.
    Case A is the two-post cluster (still live), so it escalates and its packet
    is served. Case B is the single post (already down), so it resolves and its
    packet is refused with 409.
    """
    monkeypatch.setattr(config, "DRY_RUN", True)
    started = time.perf_counter()

    # The block must actually be live before we trust "offline".
    with pytest.raises(RuntimeError):
        socket.create_connection(("example.invalid", 80), timeout=0.1)

    user_id = enroll_demo_user(client)

    loaded = client.post("/demo/load", json={"user_id": user_id})
    assert loaded.status_code == 200, loaded.text
    assert loaded.json() == {"posts_loaded": 8}

    scan = client.post("/scan", json={"user_id": user_id})
    assert scan.status_code == 200, scan.text
    assert scan.json() == {"new_cases": 2, "scanned": 8}

    listed = client.get(f"/cases/{user_id}")
    assert listed.status_code == 200, listed.text
    summaries = listed.json()
    assert len(summaries) == 2
    assert {summary["state"] for summary in summaries} == {"found"}
    assert sorted(summary["cluster_size"] for summary in summaries) == [1, 2]

    cases = db.list_cases(user_id)
    case_a = next(case for case in cases if case["cluster_size"] == 2)
    case_b = next(case for case in cases if case["cluster_size"] == 1)
    assert case_a["post_url"] == "https://example.invalid/p/post-01"
    assert case_b["post_url"] == "https://example.invalid/r/post-03"

    # Rule 11: only a blurred thumbnail before confirmation.
    original_bytes = Path(feed.get_post_by_url(case_a["post_url"])["image_path"]).read_bytes()
    blurred = client.get(f"/media/{case_a['id']}")
    assert blurred.status_code == 200
    assert blurred.headers["content-type"].startswith("image/png")
    with Image.open(io.BytesIO(blurred.content)) as thumbnail:
        assert max(thumbnail.size) <= 72
    assert blurred.content != original_bytes

    # Confirm both: is_me and non_consensual together is the only yes.
    for case in (case_a, case_b):
        confirmed = client.post(
            f"/cases/{case['id']}/confirm",
            json={"is_me": True, "non_consensual": True},
        )
        assert confirmed.status_code == 200, confirmed.text
        assert confirmed.json() == {"state": "confirmed"}

    # After confirmation the original is served, untouched.
    revealed = client.get(f"/media/{case_a['id']}")
    assert revealed.status_code == 200
    assert revealed.headers["content-type"].startswith("image/jpeg")
    assert revealed.content == original_bytes

    # Draft the notice for both. The intimate flag selects the 2h deadline.
    for case in (case_a, case_b):
        notice = client.post(f"/cases/{case['id']}/notice")
        assert notice.status_code == 200, notice.text
        body = notice.json()
        assert body["notice_pdf_url"] == f"/notice_pdf/{case['id']}"
        due_at = datetime.fromisoformat(body["due_at"].replace("Z", "+00:00"))
        remaining = due_at - datetime.now(timezone.utc)
        assert timedelta(hours=1, minutes=55) < remaining <= timedelta(hours=2, minutes=1)
        assert body["citations"], "the notice must carry its citations"
        assert all(citation["status"] in {"OK", "VERIFY"} for citation in body["citations"])
        assert any(citation["status"] == "VERIFY" for citation in body["citations"])

        pdf = client.get(body["notice_pdf_url"])
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF")

    # The clock check: A is still live -> escalated; B is down -> resolved.
    escalated = client.post(f"/timewarp/{case_a['id']}")
    assert escalated.status_code == 200, escalated.text
    assert escalated.json() == {"state": "escalated", "checked_live": True}

    resolved = client.post(f"/timewarp/{case_b['id']}")
    assert resolved.status_code == 200, resolved.text
    assert resolved.json() == {"state": "resolved", "checked_live": False}

    # Packet: only an escalated case gets one.
    packet = client.get(f"/cases/{case_a['id']}/packet")
    assert packet.status_code == 200
    assert packet.headers["content-type"].startswith("application/pdf")
    assert packet.content.startswith(b"%PDF")
    assert client.get(f"/cases/{case_b['id']}/packet").status_code == 409

    # Exactly one event per transition, including creation.
    assert [event["kind"] for event in client.get(f"/audit/{case_a['id']}").json()] == [
        "found",
        "confirmed",
        "noticed",
        "escalated",
    ]
    assert [event["kind"] for event in client.get(f"/audit/{case_b['id']}").json()] == [
        "found",
        "confirmed",
        "noticed",
        "resolved",
    ]

    final_states = {case["id"]: case["state"] for case in db.list_cases(user_id)}
    assert final_states == {
        case_a["id"]: "escalated",
        case_b["id"]: "resolved",
    }

    elapsed = time.perf_counter() - started
    print(f"\n[e2e] full offline demo: {elapsed:.1f}s (budget 90s)")
    assert elapsed < 90.0, f"the demo flow took {elapsed:.1f}s, over the 90s budget"

