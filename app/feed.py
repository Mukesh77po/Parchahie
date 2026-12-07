"""Feed feed: where candidate posts come from.

This is the seam where a real platform connector would plug in. The demo uses
``LocalCorpusSource``, which reads a seeded JSON file from ``app/demo`` and
never touches the network. A connector for a real platform would implement the
same ``FeedSource`` protocol and be swapped in here; nothing else changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, runtime_checkable

from . import config


@runtime_checkable
class FeedSource(Protocol):
    """Anything that can hand us candidate posts."""

    def posts(self) -> list[dict]:  # pragma: no cover - protocol
        ...


def _corpus_path() -> Path:
    configured = getattr(config, "CORPUS_PATH", None)
    if configured is not None:
        return Path(configured)
    return config.ROOT_DIR / "app" / "demo" / "corpus.json"


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _normalise_post(raw: dict, corpus_path: Path) -> dict:
    # The corpus file uses "image"; feed consumers get an absolute "image_path".
    # "image_path" is still accepted so older corpora keep working.
    raw_image = raw.get("image", raw.get("image_path"))
    if raw_image is None:
        raise ValueError(f"Corpus post {raw.get('id')!r} has no image")
    image_path = Path(str(raw_image))
    if not image_path.is_absolute():
        # Paths in the corpus are relative to the corpus file, not the cwd.
        image_path = (corpus_path.parent / image_path).resolve()
    return {
        "id": raw["id"],
        "platform": raw["platform"],
        "post_url": raw["post_url"],
        "image_path": image_path,
        "posted_at": raw.get("posted_at"),
        "intimate": _as_bool(raw.get("intimate")),
        "label_present": _as_bool(raw.get("label_present")),
        "still_live": _as_bool(raw.get("still_live"), default=True),
    }


class LocalCorpusSource:
    """Reads the seeded offline corpus. No network, no live platform calls."""

    def __init__(self, corpus_path: str | Path | None = None) -> None:
        self.corpus_path = Path(corpus_path) if corpus_path is not None else _corpus_path()

    def _load_raw(self) -> list[dict]:
        path = self.corpus_path
        if not path.is_file():
            raise FileNotFoundError(
                f"Corpus not found at {path}. "
                "Run: python scripts/prefetch_models.py --check  (or restore app/demo/corpus.json)"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            posts = data.get("posts", [])
        elif isinstance(data, list):
            posts = data
        else:
            raise ValueError(f"Unrecognised corpus format in {path}")
        return list(posts)

    def posts(self) -> list[dict]:
        return [_normalise_post(raw, self.corpus_path) for raw in self._load_raw()]

    def get_post_by_url(self, post_url: str) -> dict | None:
        for post in self.posts():
            if post["post_url"] == post_url:
                return post
        return None

    def still_live(self, post_url: str) -> bool:
        post = self.get_post_by_url(post_url)
        if post is None:
            return False
        return bool(post["still_live"])


_default_source = LocalCorpusSource()


def get_source() -> LocalCorpusSource:
    """The corpus the demo uses. One place to swap in a real connector."""
    return _default_source


def posts() -> list[dict]:
    return _default_source.posts()


def get_post_by_url(post_url: str) -> dict | None:
    return _default_source.get_post_by_url(post_url)


def still_live(post_url: str) -> bool:
    """Reads the corpus flag. Never checks the network."""
    return _default_source.still_live(post_url)
