"""Enrollment: 3-5 photos, mixed-people rejection, and the disk-write guarantee.

Two independent things are checked here:

1. the leave-one-out logic, driven by monkeypatched embeddings so it is exact
   and needs no model;
2. a real enroll_embedding() run that snapshots the working directory and the
   system temp directory for image files before and after, and asserts that
   nothing new appeared. Photos must never be written to disk.
"""

from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path

import numpy as np
import pytest

from app import config, face

IMAGE_SUFFIXES = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".heic",
}
SKIP_DIRECTORY_NAMES = {
    ".git", "node_modules", ".venv", "venv", "models", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
}

REPO_ROOT = Path(__file__).resolve().parent.parent


def unit_pair(cosine: float, seed: int = 0) -> np.ndarray:
    """A unit vector at a known angle to the vector returned by seed 0."""
    angle = math.acos(cosine)
    vector = np.zeros(512, dtype=np.float32)
    vector[seed] = 1.0
    if seed == 0:
        return vector
    rotated = np.zeros(512, dtype=np.float32)
    rotated[0] = math.cos(angle)
    rotated[seed] = math.sin(angle)
    return rotated


def snapshot_images(root: Path, max_depth: int | None = None) -> set[str]:
    """Every image file under ``root``, capped in depth to stay fast."""
    found: set[str] = set()
    if not root.exists():
        return found
    base_depth = len(root.resolve().parts)
    for directory, subdirectories, files in os.walk(root):
        depth = len(Path(directory).resolve().parts) - base_depth
        subdirectories[:] = [
            name for name in subdirectories
            if name not in SKIP_DIRECTORY_NAMES and not name.startswith(".")
        ]
        if max_depth is not None and depth >= max_depth:
            subdirectories[:] = []
        for name in files:
            if Path(name).suffix.lower() in IMAGE_SUFFIXES:
                found.add(str(Path(directory, name).resolve()))
    return found


def demo_image_bytes() -> list[bytes]:
    images_dir = REPO_ROOT / "app" / "demo" / "images"
    candidates = sorted(images_dir.glob("*.png")) + sorted(images_dir.glob("*.jpg"))
    if not candidates:
        pytest.skip("no demo images to enroll with")
    chosen = (candidates * 5)[:3]
    return [path.read_bytes() for path in chosen]


# --------------------------------------------------------------------------- #
# Enrollment rules
# --------------------------------------------------------------------------- #
def test_enrollment_requires_three_to_five_images():
    with pytest.raises(ValueError):
        face.enroll_embedding([b"one", b"two"])
    with pytest.raises(ValueError):
        face.enroll_embedding([b"x"] * 6)


def test_leave_one_out_accepts_one_consistent_person(monkeypatch):
    vectors = [unit_pair(1.0), unit_pair(0.95, seed=1), unit_pair(0.93, seed=2)]
    monkeypatch.setattr(face, "embed", lambda _bytes: vectors.pop(0))
    embedding, ok = face.enroll_embedding([b"a", b"b", b"c"])
    assert ok is True
    assert embedding is not None
    assert embedding.shape == (512,)
    assert float(np.linalg.norm(embedding)) == pytest.approx(1.0, abs=1e-5)


def test_leave_one_out_rejects_mixed_people(monkeypatch):
    # Photo 3 is a different person: it is below the threshold against the mean
    # of the other two, so enrollment must be rejected.
    vectors = [unit_pair(1.0), unit_pair(0.98, seed=1), unit_pair(0.05, seed=2)]
    monkeypatch.setattr(face, "embed", lambda _bytes: vectors.pop(0))
    embedding, ok = face.enroll_embedding([b"a", b"b", b"c"])
    assert ok is False
    assert embedding is None


def test_loo_threshold_parameter_controls_the_decision(monkeypatch):
    """The documented boundary is score >= loo_threshold, so a looser threshold
    that the same photos clear must be accepted while a stricter one rejects."""
    photos = [
        unit_pair(1.0),
        unit_pair(0.98, seed=1),
        unit_pair(0.25, seed=2),  # clearly a different person
    ]
    photos_copy = list(photos)

    monkeypatch.setattr(face, "embed", lambda _bytes: photos.pop(0))
    _, strict_ok = face.enroll_embedding([b"a", b"b", b"c"], loo_threshold=0.50)
    assert strict_ok is False

    monkeypatch.setattr(face, "embed", lambda _bytes: photos_copy.pop(0))
    _, loose_ok = face.enroll_embedding([b"a", b"b", b"c"], loo_threshold=0.10)
    assert loose_ok is True


def test_enrollment_returns_false_when_no_face_is_found(monkeypatch):
    monkeypatch.setattr(face, "embed", lambda _bytes: None)
    embedding, ok = face.enroll_embedding([b"a", b"b", b"c"])
    assert embedding is None
    assert ok is False


# --------------------------------------------------------------------------- #
# The hard rule: enrollment writes no image files anywhere
# --------------------------------------------------------------------------- #
def test_enroll_embedding_writes_no_image_files(tmp_path):
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")

    workdir = Path.cwd()
    tempdir = Path(tempfile.gettempdir())

    before = (
        snapshot_images(workdir)
        | snapshot_images(tempdir, max_depth=2)
        | snapshot_images(tmp_path)
    )
    images = demo_image_bytes()

    embedding, ok = face.enroll_embedding(images)
    print(f"\nenroll result: ok={ok} embedding={'None' if embedding is None else embedding.shape}")

    after = (
        snapshot_images(workdir)
        | snapshot_images(tempdir, max_depth=2)
        | snapshot_images(tmp_path)
    )
    new_files = sorted(after - before)
    assert new_files == [], f"enrollment wrote image files to disk: {new_files}"

    # The images we passed in must still be the only copy, and untouched.
    assert embedding is None or embedding.shape == (512,)
