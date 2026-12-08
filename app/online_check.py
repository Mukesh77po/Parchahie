"""Optional, consent-gated online reverse-image search.

This module is OFF by default. Nothing here runs unless ``ONLINE_CHECK=true``.
It exists so a person can ask one official reverse-image API where a photo they
own (or have consent to check) may already appear. It never scrapes a platform,
never logs in, and never fetches a result URL.

Hard boundaries enforced here and in ``app/routers/online.py``:

* The photo is read from memory, sent once to the configured provider, and
  discarded. It is never written to disk and never sent to an LLM.
* No embedding is computed for storage. The only face work is counting faces.
* Results say a visually similar image *appears on* a page. They never say who
  uploaded it, and the result URLs are not fetched.
* The provider is a single interface so a different official API could replace
  Google without touching the router or the screens. There is deliberately no
  scraping fallback.

The result helpers (``parse_account`` and ``platform_guess``) are pure
functions so the URL-only nature of the account guess is easy to test and easy
to explain.
"""

from __future__ import annotations

import base64
import os
import re
import threading
import time
from collections import deque
from typing import Protocol
from urllib.parse import unquote, urlsplit

import requests

from . import config

PROVIDER_NAME = "google_vision"
GOOGLE_VISION_ENDPOINT = "https://vision.googleapis.com/v1/images:annotate"
GOOGLE_VISION_TIMEOUT_SECONDS = 15.0

ACCOUNT_LABEL = "unverified, from URL only"

# Wording is part of the product, not decoration: a match is not proof, and an
# empty list is not proof of absence.
DISCLAIMER = (
    "Matches mean a visually similar image appears on that page. "
    "This cannot show who uploaded it, and no results does not mean the "
    "photo is not online."
)

_RATE_WINDOW_SECONDS = 3600.0
_RATE_LOCK = threading.Lock()
_recent_checks: deque[float] = deque()

# Path segments that are site features, not account handles. Returning None
# for these keeps the "only when the pattern is clear" promise.
_INSTAGRAM_RESERVED = {
    "p", "reel", "reels", "tv", "stories", "explore", "accounts", "about",
    "legal", "developer", "directory", "challenge", "emails", "session", "web",
    "privacy", "terms", "help", "api", "graphql",
}
_X_RESERVED = {
    "i", "home", "explore", "search", "settings", "notifications", "messages",
    "intent", "share", "hashtag", "login", "logout", "signup", "tos",
    "privacy", "about", "compose", "account", "following", "followers",
    "jobs", "download", "search-home", "who_to_follow",
}
_FACEBOOK_RESERVED = {
    "profile.php", "people", "pages", "groups", "watch", "marketplace",
    "sharer", "sharer.php", "login", "login.php", "help", "policies", "photo",
    "photos", "story.php", "permalink.php", "events", "fundraisers", "gaming",
    "reel", "reels", "hashtag", "search", "settings", "messages",
    "notifications", "home.php", "bookmarks", "ads", "business", "plugins",
}


class OnlineCheckError(RuntimeError):
    """Base class for an expected, user-readable online-check failure."""


class NotConfigured(OnlineCheckError):
    """No provider API key is set."""


class ProviderError(OnlineCheckError):
    """The provider could not be reached or returned an unusable answer."""


class RateLimited(OnlineCheckError):
    """The per-process check budget for the current hour is exhausted."""


class ProviderProtocol(Protocol):
    """One official reverse-image API. Implementations must not scrape."""

    name: str

    def search(self, image_bytes: bytes) -> list[dict[str, str]]:
        """Return page results as ``{"url": ..., "domain": ...}`` dicts."""


def is_configured() -> bool:
    """True when a provider key is present. Never makes a network call."""
    return bool(os.environ.get("GOOGLE_VISION_API_KEY", "").strip())


def _hostname(url: str) -> str:
    if not isinstance(url, str):
        return ""
    try:
        host = (urlsplit(url).hostname or "").lower().strip(".")
    except ValueError:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def domain_of(url: str) -> str:
    """The bare host for a result URL, or an empty string if it has none."""
    return _hostname(url)


def platform_guess(host: str) -> str:
    """Map a hostname to a small, fixed platform label. Hostname only."""
    host = (host or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    if host == "instagram.com" or host.endswith(".instagram.com"):
        return "instagram.com"
    if (
        host in {"x.com", "twitter.com"}
        or host.endswith(".x.com")
        or host.endswith(".twitter.com")
    ):
        return "x.com"
    if (
        host in {"facebook.com", "fb.com"}
        or host.endswith(".facebook.com")
        or host.endswith(".fb.com")
    ):
        return "facebook.com"
    return "other"


def parse_account(url: str) -> str | None:
    """Guess an account handle from the URL path only, when it is clear.

    Examples:
        instagram.com/someone/            -> "someone"
        x.com/someone/status/123          -> "someone"
        facebook.com/someone/             -> "someone"
        instagram.com/p/abc123/           -> None (a post, not a profile)
        example.com/anything              -> None (unknown platform)

    The guess is always presented with ``ACCOUNT_LABEL``. It is never verified
    by fetching the page.
    """
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"}:
        return None

    host = _hostname(url)
    platform = platform_guess(host)
    segments = [unquote(segment) for segment in parts.path.split("/") if segment]
    if not segments:
        return None

    first = segments[0]
    lowered = first.lower()

    if platform == "instagram.com":
        if lowered in _INSTAGRAM_RESERVED:
            return None
        return first if re.fullmatch(r"[A-Za-z0-9._]{1,30}", first) else None

    if platform == "x.com":
        if lowered in _X_RESERVED:
            return None
        return first if re.fullmatch(r"[A-Za-z0-9_]{1,15}", first) else None

    if platform == "facebook.com":
        if lowered in _FACEBOOK_RESERVED:
            return None
        return first if re.fullmatch(r"[A-Za-z0-9.]{1,50}", first) else None

    return None


def describe_result(url: str) -> dict[str, str | None]:
    """Build one API result row from a URL, without fetching the URL."""
    domain = domain_of(url)
    return {
        "url": url,
        "domain": domain,
        "platform_guess": platform_guess(domain),
        "possible_account": parse_account(url),
        "possible_account_label": ACCOUNT_LABEL,
    }


class GoogleVisionProvider:
    """Google Cloud Vision Web Detection over HTTPS.

    The API key is read from ``GOOGLE_VISION_API_KEY`` at construction time.
    No key, no call: the router turns ``NotConfigured`` into a clear 503.
    """

    name = PROVIDER_NAME

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key if api_key is not None else os.environ.get(
            "GOOGLE_VISION_API_KEY", ""
        )
        self._api_key = key.strip()
        if not self._api_key:
            raise NotConfigured(
                "Online check is not configured. Set GOOGLE_VISION_API_KEY on "
                "the server to use Google Cloud Vision Web Detection."
            )

    def search(self, image_bytes: bytes) -> list[dict[str, str]]:
        """Ask Vision where this image appears. Returns page URLs only."""
        if not isinstance(image_bytes, (bytes, bytearray, memoryview)):
            raise ProviderError("The photo could not be read.")
        payload = {
            "requests": [
                {
                    "image": {
                        "content": base64.b64encode(bytes(image_bytes)).decode(
                            "ascii"
                        )
                    },
                    "features": [{"type": "WEB_DETECTION", "maxResults": 10}],
                }
            ]
        }

        try:
            response = requests.post(
                GOOGLE_VISION_ENDPOINT,
                params={"key": self._api_key},
                json=payload,
                timeout=GOOGLE_VISION_TIMEOUT_SECONDS,
            )
        except requests.Timeout as exc:
            raise ProviderError(
                "Reverse image search timed out. Check the internet connection "
                "and try again."
            ) from exc
        except requests.RequestException as exc:
            raise ProviderError(
                "Reverse image search could not reach Google. Check the "
                "internet connection and try again."
            ) from exc

        if response.status_code == 400:
            raise ProviderError(
                "Google rejected the photo. Try a clear JPEG or PNG of one "
                "person."
            )
        if response.status_code in {401, 403}:
            raise ProviderError(
                "Google rejected GOOGLE_VISION_API_KEY. Check that the Vision "
                "API is enabled and the key is valid."
            )
        if response.status_code == 429:
            raise ProviderError(
                "Google is rate-limiting this key. Wait a minute and try again."
            )
        if response.status_code >= 400:
            raise ProviderError(
                f"Reverse image search failed (Google returned HTTP "
                f"{response.status_code})."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Reverse image search failed: Google returned an unreadable "
                "response."
            ) from exc

        return self._parse_body(body)

    @staticmethod
    def _parse_body(body: object) -> list[dict[str, str]]:
        if not isinstance(body, dict):
            raise ProviderError(
                "Reverse image search failed: Google returned an unexpected "
                "response."
            )
        responses = body.get("responses")
        if not isinstance(responses, list) or not responses:
            return []
        first = responses[0]
        if not isinstance(first, dict):
            return []
        if first.get("error"):
            raise ProviderError(
                "Google could not analyse this photo. Try a clear JPEG or PNG "
                "of one person."
            )

        web = first.get("webDetection")
        if not isinstance(web, dict):
            return []

        urls: list[str] = []
        for item in web.get("pagesWithMatchingImages") or []:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if isinstance(url, str) and url.startswith(("http://", "https://")):
                urls.append(url)

        seen: set[str] = set()
        results: list[dict[str, str]] = []
        for url in urls:
            if url in seen:
                continue
            seen.add(url)
            domain = domain_of(url)
            if not domain:
                continue
            results.append({"url": url, "domain": domain})
            if len(results) >= 20:
                break
        return results


def get_provider() -> ProviderProtocol:
    """The one configured provider. Raises ``NotConfigured`` without a key."""
    return GoogleVisionProvider()


def _prune_locked(now: float, limit: int) -> None:
    cutoff = now - _RATE_WINDOW_SECONDS
    while _recent_checks and _recent_checks[0] <= cutoff:
        _recent_checks.popleft()


def consume_rate_limit(now: float | None = None) -> None:
    """Reserve one check in this process's hourly budget, or raise."""
    moment = time.monotonic() if now is None else float(now)
    limit = max(0, int(config.ONLINE_RATE_LIMIT))
    with _RATE_LOCK:
        _prune_locked(moment, limit)
        if len(_recent_checks) >= limit:
            raise RateLimited(
                f"Online check is limited to {limit} checks per hour on this "
                "server. Try again later."
            )
        _recent_checks.append(moment)


def rate_limit_remaining(now: float | None = None) -> int:
    """How many checks this process may still make in the current hour."""
    moment = time.monotonic() if now is None else float(now)
    limit = max(0, int(config.ONLINE_RATE_LIMIT))
    with _RATE_LOCK:
        _prune_locked(moment, limit)
        return max(0, limit - len(_recent_checks))


def reset_rate_limit() -> None:
    """Clear the in-process budget. Used by tests, never by the app."""
    with _RATE_LOCK:
        _recent_checks.clear()
