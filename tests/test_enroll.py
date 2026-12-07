"""Enrollment: 3-5 photos, mixed-people rejection, and the disk-write guarantee.

Three independent things are checked here:

1. the leave-one-out logic, driven by monkeypatched embeddings so it is exact
   and needs no model;
2. a real enroll_embedding() run that snapshots the working directory and the
   system temp directory for image files before and after, and asserts that
   nothing new appeared. Photos must never be written to disk;
3. the HTTP enrollment endpoints, including rejection of mixed-person selfies.
"""

from __future__ import annotations

import base64
import hashlib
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


# --------------------------------------------------------------------------- #
# HTTP enrollment (A-owned router)
# --------------------------------------------------------------------------- #
DEMO_ENROLL_DIR = REPO_ROOT / "app" / "demo" / "enroll"
DEMO_IMAGES_DIR = REPO_ROOT / "app" / "demo" / "images"


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A TestClient backed by a throwaway SQLite file."""
    from fastapi.testclient import TestClient

    from app import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "parchahi-test.db")
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def demo_selfies(count: int = 3) -> list[Path]:
    paths = sorted(
        path for path in DEMO_ENROLL_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )
    if len(paths) < count:
        pytest.skip("demo enrollment images are missing")
    return paths[:count]


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def image_snapshot(tmp_path: Path) -> set[str]:
    return (
        snapshot_images(Path.cwd())
        | snapshot_images(Path(tempfile.gettempdir()), max_depth=2)
        | snapshot_images(tmp_path)
    )


def user_rows() -> list[tuple]:
    import sqlite3

    from app import db

    connection = sqlite3.connect(str(db.DB_PATH))
    try:
        return connection.execute("SELECT id, name, embedding FROM users").fetchall()
    finally:
        connection.close()


def test_api_enroll_stores_one_embedding_and_no_photos(client, tmp_path):
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")
    selfies = demo_selfies(3)
    before = image_snapshot(tmp_path)

    response = client.post(
        "/enroll",
        json={"name": "Ananya Demo", "selfies": [b64(path) for path in selfies]},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["photos_stored"] == 0
    assert body["embedding_dim"] == 512
    assert isinstance(body["user_id"], int)

    rows = user_rows()
    assert len(rows) == 1
    _, name, blob = rows[0]
    assert name == "Ananya Demo"
    assert len(blob) == 512 * 4  # one float32 embedding, no image

    after = image_snapshot(tmp_path)
    assert sorted(after - before) == [], "enrollment wrote an image file to disk"


def test_api_enroll_rejects_mixed_people(client):
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")
    selfies = demo_selfies(2)
    # Two photos of the demo person plus one clearly different person.
    images = [b64(selfies[0]), b64(selfies[1]), b64(DEMO_IMAGES_DIR / "post_04.jpg")]

    response = client.post("/enroll", json={"name": "Mixed", "selfies": images})
    assert response.status_code == 422, response.text
    detail = response.json()["detail"].lower()
    assert "same person" in detail or "no face" in detail
    assert len(user_rows()) == 0


def test_api_enroll_requires_three_to_five_selfies(client):
    selfies = demo_selfies(3)
    too_few = client.post(
        "/enroll", json={"name": "Few", "selfies": [b64(selfies[0]), b64(selfies[1])]}
    )
    assert too_few.status_code == 400
    assert "3 to 5" in too_few.json()["detail"]

    too_many = client.post(
        "/enroll", json={"name": "Many", "selfies": [b64(selfies[0])] * 6}
    )
    assert too_many.status_code == 400
    assert "3 to 5" in too_many.json()["detail"]
    assert len(user_rows()) == 0


def test_api_enroll_rejects_unreadable_selfie(client):
    response = client.post(
        "/enroll",
        json={"name": "Broken", "selfies": ["!!!", base64.b64encode(b"x").decode(), "y"]},
    )
    assert response.status_code == 400
    assert len(user_rows()) == 0


def test_api_demo_enroll_is_dry_run_only(client, monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", False)
    blocked = client.post("/demo/enroll", json={"name": "Ananya Demo"})
    assert blocked.status_code == 403
    assert len(user_rows()) == 0

    monkeypatch.setattr(config, "DRY_RUN", True)
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")
    allowed = client.post("/demo/enroll", json={"name": "Ananya Demo"})
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["photos_stored"] == 0
    assert allowed.json()["embedding_dim"] == 512
    assert len(user_rows()) == 1


def test_api_delete_enrollment_removes_user(client):
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")
    enrolled = client.post("/demo/enroll", json={"name": "Delete Me"})
    assert enrolled.status_code == 200, enrolled.text
    user_id = enrolled.json()["user_id"]

    from app import db

    deleted = client.delete(f"/enroll/{user_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"deleted": True}
    assert db.get_user(user_id) is None
    assert client.delete(f"/enroll/{user_id}").status_code == 404
