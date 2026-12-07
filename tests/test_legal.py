from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import db
from app.legal import rules
from app.legal.notice import accept_llm, integrity_ok, render_notice


def make_case(**overrides):
    case = {
        "id": 7,
        "user_id": 1,
        "platform": "ExampleSocial",
        "post_url": "https://example.test/post/7",
        "face_score": 0.91,
        "pdq_hash": b"\x00\x01",
        "cluster_id": "cluster-a",
        "cluster_size": 1,
        "fake_score": None,
        "nsfw_score": None,
        "label_present": False,
        "intimate": False,
        "state": "confirmed",
        "due_at": "2026-12-07T12:00:00Z",
        "created_at": "2026-12-07T09:00:00Z",
        "updated_at": "2026-12-07T09:10:00Z",
    }
    case.update(overrides)
    return case


# ---------------------------------------------------------------------------
# Deadline rule
# ---------------------------------------------------------------------------


def test_pick_deadline_intimate_is_two_hours():
    assert rules.pick_deadline(make_case(intimate=True)) == timedelta(hours=2)


def test_pick_deadline_non_intimate_low_scores_is_three_hours():
    case = make_case(intimate=False, nsfw_score=0.01, fake_score=0.01)
    assert rules.pick_deadline(case) == timedelta(hours=3)


def test_pick_deadline_none_scores_does_not_raise():
    case = make_case(intimate=False, nsfw_score=None, fake_score=None)
    assert rules.pick_deadline(case) == timedelta(hours=3)
    assert rules.pick_deadline({}) == timedelta(hours=3)


def test_pick_deadline_each_signal_crosses_two_hour_threshold():
    assert (
        rules.pick_deadline(make_case(intimate=False, nsfw_score=0.99))
        == timedelta(hours=2)
    )
    assert (
        rules.pick_deadline(make_case(intimate=False, fake_score=0.99))
        == timedelta(hours=2)
    )


def test_pick_deadline_does_not_mutate_input():
    case = make_case(intimate=True, nsfw_score=0.99, fake_score=0.99)
    before = copy.deepcopy(case)
    rules.pick_deadline(case)
    assert case == before


def test_labelling_ground_is_available_only_when_label_missing():
    assert rules.labelling_ground(make_case(label_present=False)) is True
    assert rules.labelling_ground(make_case(label_present=True)) is False


def test_citation_statuses_and_2026_claims_are_marked_verify():
    assert all(item["status"] in {"OK", "VERIFY"} for item in rules.CITATIONS.values())
    verify_text = " ".join(
        item["text"]
        for item in rules.CITATIONS.values()
        if item["status"] == "VERIFY"
    )
    assert "Rule [VERIFY]" in verify_text
    assert "2-hour" in verify_text
    assert "3-hour" in verify_text
    assert "labelling" in verify_text.lower()
    assert rules.CITATIONS["DISCLAIMER"]["text"] == (
        "Generated draft — not legal advice."
    )


# ---------------------------------------------------------------------------
# Notice integrity gate
# ---------------------------------------------------------------------------


def test_notice_contains_deadline_citations_and_disclaimer():
    case = make_case(intimate=True)
    rendered = render_notice(case)
    assert "2 hours" in rendered
    assert "Section 66E" in rendered
    assert "cybercrime.gov.in" in rendered
    assert rules.CITATIONS["DISCLAIMER"]["text"] in rendered
    assert integrity_ok(rendered, rendered)


def test_changed_section_number_falls_back_to_template():
    template = render_notice(make_case(intimate=True))
    candidate = template.replace("Section 66E", "Section 66F")
    assert not integrity_ok(template, candidate)
    assert accept_llm(template, candidate) == template


def test_changed_rule_placeholder_falls_back_to_template():
    template = render_notice(make_case(intimate=True))
    candidate = template.replace("Rule [VERIFY]", "Rule 9")
    assert not integrity_ok(template, candidate)
    assert accept_llm(template, candidate) == template


def test_changed_deadline_falls_back_to_template():
    template = render_notice(make_case(intimate=True))
    candidate = template.replace("2 hours", "3 hours")
    assert not integrity_ok(template, candidate)
    assert accept_llm(template, candidate) == template


def test_dropped_disclaimer_falls_back_to_template():
    template = render_notice(make_case(intimate=True))
    candidate = template.replace(rules.CITATIONS["DISCLAIMER"]["text"], "")
    assert not integrity_ok(template, candidate)
    assert accept_llm(template, candidate) == template


def test_missing_candidate_and_bad_type_fall_back_to_template():
    template = render_notice(make_case(intimate=True))
    assert accept_llm(template, None) == template
    assert integrity_ok(template, None) is False


# ---------------------------------------------------------------------------
# Database and state machine
# ---------------------------------------------------------------------------


@pytest.fixture()
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "netra.db")
    db.init_db()
    return db


def new_user(database) -> int:
    return database.create_user("Demo User", b"\x00\x01\x02")


def new_case(database, user_id: int, **overrides):
    values = {
        "user_id": user_id,
        "platform": "ExampleSocial",
        "post_url": "https://example.test/post/1",
        "face_score": 0.91,
        "pdq_hash": b"\xaa\xbb",
        "cluster_id": "cluster-a",
        "cluster_size": 1,
        "fake_score": None,
        "nsfw_score": None,
        "label_present": False,
        "intimate": False,
    }
    values.update(overrides)
    return database.create_case(**values)


def test_create_case_writes_exactly_one_found_event(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    case = database.get_case(case_id)
    assert case is not None
    assert case["state"] == "found"
    assert case["label_present"] is False
    assert case["intimate"] is False

    events = database.list_events(case_id)
    assert [event["kind"] for event in events] == ["found"]


def test_legal_transitions_write_one_event_each_in_order(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    database.transition(case_id, "confirmed")
    database.transition(case_id, "noticed")
    database.transition(case_id, "resolved")

    assert [event["kind"] for event in database.list_events(case_id)] == [
        "found",
        "confirmed",
        "noticed",
        "resolved",
    ]
    assert database.get_case(case_id)["state"] == "resolved"


def test_escalation_branch_also_writes_one_event(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    database.transition(case_id, "confirmed")
    database.transition(case_id, "noticed")
    database.transition(case_id, "escalated")

    assert [event["kind"] for event in database.list_events(case_id)] == [
        "found",
        "confirmed",
        "noticed",
        "escalated",
    ]


def test_illegal_transitions_raise_without_writing_an_event(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    with pytest.raises(ValueError):
        database.transition(case_id, "noticed")
    with pytest.raises(ValueError):
        database.transition(case_id, "found")

    assert database.get_case(case_id)["state"] == "found"
    assert [event["kind"] for event in database.list_events(case_id)] == ["found"]


def test_found_to_dismissed_works_and_dismissed_to_noticed_is_rejected(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    database.transition(case_id, "dismissed")
    assert database.get_case(case_id)["state"] == "dismissed"

    with pytest.raises(ValueError):
        database.transition(case_id, "noticed")

    assert database.get_case(case_id)["state"] == "dismissed"
    assert [event["kind"] for event in database.list_events(case_id)] == [
        "found",
        "dismissed",
    ]


def test_transition_payload_due_at_and_one_event(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)
    due_at = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)

    database.transition(
        case_id,
        "confirmed",
        payload={"is_me": True, "non_consensual": True},
        due_at=due_at,
    )

    case = database.get_case(case_id)
    assert case["state"] == "confirmed"
    assert case["due_at"].startswith("2026-12-07T12:00:00")

    events = database.list_events(case_id)
    assert len(events) == 2
    assert events[-1]["kind"] == "confirmed"
    assert json.loads(events[-1]["payload_json"]) == {
        "is_me": True,
        "non_consensual": True,
    }


def test_delete_user_removes_their_cases(database):
    user_id = new_user(database)
    case_id = new_case(database, user_id)

    database.delete_user(user_id)

    assert database.get_user(user_id) is None
    assert database.get_case(case_id) is None
    assert database.list_cases(user_id) == []
    assert database.list_events(case_id) == []
