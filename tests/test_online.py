"""Online check: off by default, consent-gated, provider mocked.

No test here calls the real Google API. The provider is either a local fake or
``requests.post`` is monkeypatched. The photo never leaves memory, and the disk
snapshot is reused from the enrollment tests.
"""

from __future__ import annotations

import base64
import io
import sqlite3

import pytest
import requests
from fastapi.testclient import TestClient
from PIL import Image

from app import config, db, face, online_check
from app.main import app
from test_enroll import image_snapshot


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "parchahi-online.db")
    monkeypatch.setattr(config, "PDF_DIR", tmp_path / "pdfs")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    online_check.reset_rate_limit()
    yield
    online_check.reset_rate_limit()


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", True)
    monkeypatch.setenv("GOOGLE_VISION_API_KEY", "test-key-not-real")
    # The route only needs the face count; no model, no embedding, no disk.
    monkeypatch.setattr(face, "count_faces", lambda _data: 1)


class FakeProvider:
    name = "fake_vision"
    supports_upload = True

    def __init__(self, urls=None, error=None):
        self.urls = list(urls or [])
        self.error = error
        self.calls: list[bytes] = []
        self.url_calls: list[str] = []

    def _rows(self):
        if self.error is not None:
            raise self.error
        return [
            {"url": url, "domain": online_check.domain_of(url)}
            for url in self.urls
        ]

    def search(self, image_bytes):
        self.calls.append(image_bytes)
        return self._rows()

    def search_url(self, image_url):
        self.url_calls.append(image_url)
        return self._rows()


@pytest.fixture
def provider(monkeypatch):
    fake = FakeProvider(
        [
            "https://www.instagram.com/someone/",
            "https://x.com/someone_2/status/99",
            "https://example.com/whatever",
        ]
    )
    monkeypatch.setattr(online_check, "get_provider", lambda: fake)
    return fake


def photo_b64() -> str:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 140, 160)).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def check(client, **overrides):
    body = {
        "subject_label": "Ananya Demo",
        "consent": True,
        "photo": photo_b64(),
    }
    body.update(overrides)
    return client.post("/online/check", json=body)


def check_url(client, image_url, **overrides):
    body = {
        "subject_label": "Ananya Demo",
        "consent": True,
        "image_url": image_url,
    }
    body.update(overrides)
    return client.post("/online/check", json=body)


def table_columns(name: str) -> list[str]:
    connection = sqlite3.connect(str(db.DB_PATH))
    try:
        return [row[1] for row in connection.execute(f"PRAGMA table_info({name})")]
    finally:
        connection.close()


def table_count(name: str) -> int:
    connection = sqlite3.connect(str(db.DB_PATH))
    try:
        return int(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
    finally:
        connection.close()


# --------------------------------------------------------------------------- #
# Off by default
# --------------------------------------------------------------------------- #
def test_online_check_is_403_when_unset(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", False)
    monkeypatch.delenv("ONLINE_CHECK", raising=False)

    response = check(client)
    assert response.status_code == 403, response.text
    assert "disabled" in response.json()["detail"].lower()
    assert db.list_online_checks() == []


def test_status_is_a_probe_even_when_disabled(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", False)
    body = client.get("/online/status").json()
    assert body["enabled"] is False
    assert body["configured"] in {True, False}


def test_status_reports_configuration(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", True)
    monkeypatch.delenv("ONLINE_PROVIDER", raising=False)

    monkeypatch.delenv("GOOGLE_VISION_API_KEY", raising=False)
    assert client.get("/online/status").json() == {
        "enabled": True,
        "configured": False,
        "provider": "google_vision",
        "supports_upload": True,
    }

    monkeypatch.setenv("GOOGLE_VISION_API_KEY", "test-key-not-real")
    assert client.get("/online/status").json() == {
        "enabled": True,
        "configured": True,
        "provider": "google_vision",
        "supports_upload": True,
    }


def test_status_reports_url_only_providers(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", True)
    monkeypatch.delenv("GOOGLE_VISION_API_KEY", raising=False)

    monkeypatch.setenv("ONLINE_PROVIDER", "serpapi_google_lens")
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    body = client.get("/online/status").json()
    assert body == {
        "enabled": True,
        "configured": False,
        "provider": "serpapi_google_lens",
        "supports_upload": False,
    }

    monkeypatch.setenv("SERPAPI_API_KEY", "test-key-not-real")
    assert client.get("/online/status").json()["configured"] is True

    monkeypatch.setenv("ONLINE_PROVIDER", "openwebninja")
    monkeypatch.setenv("OPENWEBNINJA_API_KEY", "test-key-not-real")
    body = client.get("/online/status").json()
    assert body == {
        "enabled": True,
        "configured": True,
        "provider": "openwebninja",
        "supports_upload": False,
    }


# --------------------------------------------------------------------------- #
# Consent and label gate
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "overrides",
    [
        {"consent": False},
        {"consent": False, "subject_label": "Ananya Demo"},
        {"consent": True, "subject_label": ""},
        {"consent": True, "subject_label": "   "},
    ],
)
def test_consent_and_subject_label_are_required(
    client, enabled, provider, overrides
):
    response = check(client, **overrides)
    assert response.status_code == 400, response.text
    assert provider.calls == []
    assert db.list_online_checks() == []


# --------------------------------------------------------------------------- #
# One person per check
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("count", "needle"),
    [(0, "no face"), (2, "2 faces"), (3, "3 faces")],
)
def test_exactly_one_face_is_required(client, enabled, provider, monkeypatch, count, needle):
    monkeypatch.setattr(face, "count_faces", lambda _data: count)

    response = check(client)
    assert response.status_code == 400, response.text
    detail = response.json()["detail"].lower()
    assert "one person per check" in detail
    assert needle in detail
    assert provider.calls == []
    assert db.list_online_checks() == []


# --------------------------------------------------------------------------- #
# Results are URL-only interpretations
# --------------------------------------------------------------------------- #
def test_results_parse_platform_and_account_from_url_only(client, enabled, provider):
    response = check(client)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["disclaimer"] == online_check.DISCLAIMER
    assert "cannot show who uploaded it" in body["disclaimer"]
    assert body["checked_at"].endswith("Z")
    assert len(body["results"]) == 3

    instagram, x_result, other = body["results"]
    assert instagram["domain"] == "instagram.com"
    assert instagram["platform_guess"] == "instagram.com"
    assert instagram["possible_account"] == "someone"
    assert instagram["possible_account_label"] == "unverified, from URL only"

    assert x_result["domain"] == "x.com"
    assert x_result["platform_guess"] == "x.com"
    assert x_result["possible_account"] == "someone_2"

    assert other["domain"] == "example.com"
    assert other["platform_guess"] == "other"
    assert other["possible_account"] is None
    assert other["possible_account_label"] == "unverified, from URL only"

    # The photo reached the provider as bytes, held in memory only.
    assert len(provider.calls) == 1
    assert provider.calls[0].startswith(b"\x89PNG")


def test_url_mode_uses_provider_without_fetching(client, enabled, provider):
    url = "https://www.instagram.com/someone/"
    response = check_url(client, url)
    assert response.status_code == 200, response.text
    body = response.json()

    assert provider.url_calls == [url]
    assert provider.calls == []
    assert len(body["results"]) == 3
    assert body["results"][0]["domain"] == "instagram.com"
    assert body["results"][0]["platform_guess"] == "instagram.com"
    assert body["results"][0]["possible_account"] == "someone"

    rows = db.list_online_checks()
    assert len(rows) == 1
    assert rows[0]["provider"] == "fake_vision"
    assert "url" not in table_columns("online_checks")


@pytest.mark.parametrize(
    "image_url",
    [
        "not a url",
        "ftp://example.com/photo.jpg",
        "file:///etc/passwd",
        "http://localhost/photo.jpg",
        "http://localhost:8000/photo.jpg",
        "http://127.0.0.1/photo.jpg",
        "http://0.0.0.0/photo.jpg",
        "http://10.0.0.1/photo.jpg",
        "http://172.16.0.1/photo.jpg",
        "http://192.168.1.5/photo.jpg",
        "http://169.254.1.1/photo.jpg",
        "http://[::1]/photo.jpg",
        "https://user:pass@example.com/photo.jpg",
    ],
)
def test_url_mode_rejects_non_public_urls(client, enabled, provider, image_url):
    response = check_url(client, image_url)
    assert response.status_code == 400, response.text
    assert provider.url_calls == []
    assert provider.calls == []
    assert db.list_online_checks() == []


def test_url_mode_accepts_a_public_https_url(client, enabled, provider):
    response = check_url(client, "https://cdn.example.com/photo.jpg")
    assert response.status_code == 200, response.text
    assert provider.url_calls == ["https://cdn.example.com/photo.jpg"]


def test_both_or_neither_input_is_rejected(client, enabled, provider):
    both = check(client, image_url="https://example.com/photo.jpg")
    assert both.status_code == 400, both.text
    assert "not both" in both.json()["detail"].lower()

    neither = client.post(
        "/online/check",
        json={"subject_label": "Ananya Demo", "consent": True},
    )
    assert neither.status_code == 400, neither.text

    assert provider.calls == []
    assert provider.url_calls == []
    assert db.list_online_checks() == []


def test_upload_is_rejected_when_the_provider_is_url_only(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", True)
    monkeypatch.setenv("ONLINE_PROVIDER", "serpapi_google_lens")
    monkeypatch.setenv("SERPAPI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(face, "count_faces", lambda _data: 1)

    response = check(client)
    assert response.status_code == 400, response.text
    assert "upload not supported by this provider" in response.json()["detail"].lower()
    assert db.list_online_checks() == []


def test_audit_row_has_no_urls_and_no_case_rows(client, enabled, provider):
    response = check(client)
    assert response.status_code == 200, response.text

    rows = db.list_online_checks()
    assert len(rows) == 1
    row = rows[0]
    assert row["subject_label"] == "Ananya Demo"
    assert row["result_count"] == 3
    assert row["provider"] == "fake_vision"
    assert row["consent_at"].endswith("Z")

    columns = table_columns("online_checks")
    assert columns == [
        "id",
        "subject_label",
        "consent_at",
        "result_count",
        "provider",
    ]
    assert not {"url", "urls", "image", "photo", "embedding"} & set(columns)

    # An online check never creates a case or an event.
    assert table_count("cases") == 0
    assert table_count("events") == 0


def test_no_image_file_is_written_during_a_check(client, enabled, provider, tmp_path):
    before = image_snapshot(tmp_path)
    response = check(client)
    assert response.status_code == 200, response.text
    after = image_snapshot(tmp_path)
    assert sorted(after - before) == [], "online check wrote an image file to disk"


# --------------------------------------------------------------------------- #
# Clean provider errors
# --------------------------------------------------------------------------- #
def test_missing_key_is_a_clean_503(client, monkeypatch):
    monkeypatch.setattr(config, "ONLINE_CHECK", True)
    monkeypatch.delenv("GOOGLE_VISION_API_KEY", raising=False)
    monkeypatch.setattr(face, "count_faces", lambda _data: 1)

    response = check(client)
    assert response.status_code == 503, response.text
    assert "not configured" in response.json()["detail"].lower()
    assert db.list_online_checks() == []


def test_provider_failure_is_a_clean_502_without_an_audit_row(
    client, enabled, monkeypatch
):
    fake = FakeProvider(
        error=online_check.ProviderError(
            "Reverse image search could not reach Google. Check the internet "
            "connection and try again."
        )
    )
    monkeypatch.setattr(online_check, "get_provider", lambda: fake)

    response = check(client)
    assert response.status_code == 502, response.text
    assert "could not reach google" in response.json()["detail"].lower()
    assert db.list_online_checks() == []


def test_google_timeout_becomes_a_provider_error(monkeypatch):
    provider = online_check.GoogleVisionProvider(api_key="test-key-not-real")

    def timed_out(*_args, **_kwargs):
        raise requests.Timeout("slow")

    monkeypatch.setattr(online_check.requests, "post", timed_out)
    with pytest.raises(online_check.ProviderError) as excinfo:
        provider.search(b"image-bytes")
    assert "timed out" in str(excinfo.value).lower()


def test_google_auth_error_does_not_echo_the_key(monkeypatch):
    provider = online_check.GoogleVisionProvider(api_key="secret-key-value")

    class Rejected:
        status_code = 403

    monkeypatch.setattr(
        online_check.requests, "post", lambda *_args, **_kwargs: Rejected()
    )
    with pytest.raises(online_check.ProviderError) as excinfo:
        provider.search(b"image-bytes")
    message = str(excinfo.value)
    assert "GOOGLE_VISION_API_KEY" in message
    assert "secret-key-value" not in message


# --------------------------------------------------------------------------- #
# Rate limit and URL helpers
# --------------------------------------------------------------------------- #
def test_five_checks_per_hour_then_429(client, enabled, provider):
    for index in range(config.ONLINE_RATE_LIMIT):
        response = check(client)
        assert response.status_code == 200, (index, response.text)

    blocked = check(client)
    assert blocked.status_code == 429, blocked.text
    assert "5 checks per hour" in blocked.json()["detail"]
    assert len(db.list_online_checks()) == config.ONLINE_RATE_LIMIT
    assert len(provider.calls) == config.ONLINE_RATE_LIMIT


@pytest.mark.parametrize(
    ("url", "platform", "account"),
    [
        ("https://www.instagram.com/someone/", "instagram.com", "someone"),
        ("https://instagram.com/someone", "instagram.com", "someone"),
        ("https://instagram.com/p/abc123/", "instagram.com", None),
        ("https://instagram.com/stories/someone/1/", "instagram.com", None),
        ("https://x.com/someone/status/1", "x.com", "someone"),
        ("https://twitter.com/someone/status/1", "x.com", "someone"),
        ("https://x.com/i/status/1", "x.com", None),
        ("https://www.facebook.com/someone/", "facebook.com", "someone"),
        ("https://facebook.com/groups/1/", "facebook.com", None),
        ("https://example.com/someone/", "other", None),
    ],
)
def test_url_helpers(url, platform, account):
    domain = online_check.domain_of(url)
    assert online_check.platform_guess(domain) == platform
    assert online_check.parse_account(url) == account
