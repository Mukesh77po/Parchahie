"""Vision API (A-owned): enroll, demo data, scan.

Every image here is handled in memory. Only a 512-d float32 embedding is
persisted, via ``db.create_user``. No photo, no face crop and no embedding is
ever written to disk or handed to a network service.
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import cluster, config, db, face, feed, signals

router = APIRouter(tags=["vision"])

MIN_SELFIES = 3
MAX_SELFIES = 5
EMBEDDING_DIM = 512

DEMO_ENROLL_DIR = Path(__file__).resolve().parent.parent / "demo" / "enroll"
_DEMO_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

# /scan is called more than once during a rehearsal. Embeddings and deepfake
# scores are pure functions of the file bytes, so cache them per file version
# to keep the second run fast. Nothing is written to disk.
_embedding_cache: dict[str, tuple[tuple[int, int], object]] = {}
_signal_cache: dict[str, tuple[tuple[int, int], dict]] = {}


# --------------------------------------------------------------------------- #
# Request bodies
# --------------------------------------------------------------------------- #
class EnrollRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    selfies: list[str] = Field(default_factory=list)


class DemoEnrollRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class UserRequest(BaseModel):
    user_id: int


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _decode_base64_image(value: str) -> bytes:
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=400, detail="Each selfie must be base64 text")
    payload = value
    if payload.startswith("data:"):
        _, _, payload = payload.partition(",")
    try:
        data = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Selfie is not valid base64") from exc
    if not data:
        raise HTTPException(status_code=400, detail="Selfie decoded to zero bytes")
    return data


def _stamp(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return (stat.st_mtime_ns, stat.st_size)


def _cached_embedding(path: Path, data: bytes):
    key = str(path)
    stamp = _stamp(path)
    cached = _embedding_cache.get(key)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    embedding = face.embed(data)
    _embedding_cache[key] = (stamp, embedding)
    return embedding


def _cached_signals(path: Path, data: bytes) -> dict:
    key = str(path)
    stamp = _stamp(path)
    cached = _signal_cache.get(key)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    result = signals.harm_signals(data, image_path=path)
    _signal_cache[key] = (stamp, result)
    return result


def _enrollment_failure_detail(images: list[bytes]) -> str:
    """Say *why* enrollment failed, so the user can fix the photos.

    Only runs on the failure path, so the extra embeddings cost nothing on the
    happy path.
    """
    missing = 0
    for image_bytes in images:
        if face.embed(image_bytes) is None:
            missing += 1
    if missing:
        return (
            f"Enrollment rejected: no face was found in {missing} of "
            f"{len(images)} selfies. Use clear, front-facing photos of one person."
        )
    return (
        "Enrollment rejected: the selfies do not look like the same person "
        f"(leave-one-out similarity below {config.ENROLL_LOO_THRESHOLD:.2f}). "
        f"Use {MIN_SELFIES}-{MAX_SELFIES} photos of one face."
    )


def _enroll(name: str, images: list[bytes]) -> dict:
    name = (name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="A name is required")
    if not MIN_SELFIES <= len(images) <= MAX_SELFIES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Enrollment needs {MIN_SELFIES} to {MAX_SELFIES} selfies, "
                f"got {len(images)}"
            ),
        )

    try:
        embedding, ok = face.enroll_embedding(images)
    except face.FaceModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not ok or embedding is None:
        raise HTTPException(status_code=422, detail=_enrollment_failure_detail(images))

    user_id = db.create_user(name, face.embedding_to_bytes(embedding))
    return {
        "user_id": user_id,
        "photos_stored": 0,  # the images never leave this function
        "embedding_dim": int(embedding.size),
    }


def _demo_selfies() -> list[bytes]:
    if not DEMO_ENROLL_DIR.is_dir():
        raise HTTPException(
            status_code=500,
            detail=f"Demo selfies are missing from {DEMO_ENROLL_DIR}",
        )
    paths = sorted(
        path
        for path in DEMO_ENROLL_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in _DEMO_IMAGE_SUFFIXES
    )
    if not MIN_SELFIES <= len(paths) <= MAX_SELFIES:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Demo enrollment needs {MIN_SELFIES}-{MAX_SELFIES} images in "
                f"{DEMO_ENROLL_DIR}, found {len(paths)}"
            ),
        )
    return [path.read_bytes() for path in paths]


def _require_demo_mode() -> None:
    if not config.DRY_RUN:
        raise HTTPException(
            status_code=403,
            detail="Demo endpoints are only available while DRY_RUN is true",
        )


def _get_user_or_404(user_id: int) -> dict:
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail=f"User {user_id} does not exist")
    return user


# --------------------------------------------------------------------------- #
# Enrollment
# --------------------------------------------------------------------------- #
@router.post("/enroll")
def enroll(payload: EnrollRequest) -> dict:
    """Enroll from base64 selfies: 3-5 photos of one face, in memory only."""
    images = [_decode_base64_image(value) for value in payload.selfies]
    return _enroll(payload.name, images)


@router.post("/demo/enroll")
def demo_enroll(payload: DemoEnrollRequest) -> dict:
    """Enroll the seeded demo person from app/demo/enroll/."""
    _require_demo_mode()
    return _enroll(payload.name, _demo_selfies())


@router.delete("/enroll/{user_id}")
def delete_enrollment(user_id: int) -> dict:
    _get_user_or_404(user_id)
    db.delete_user(user_id)
    return {"deleted": True}


# --------------------------------------------------------------------------- #
# Demo corpus
# --------------------------------------------------------------------------- #
@router.post("/demo/load")
def demo_load(payload: UserRequest) -> dict:
    """Report the seeded corpus. Cases are created by /scan, never here."""
    _require_demo_mode()
    _get_user_or_404(payload.user_id)
    return {"posts_loaded": len(feed.posts())}


# --------------------------------------------------------------------------- #
# Scan
# --------------------------------------------------------------------------- #
@router.post("/scan")
def scan(payload: UserRequest) -> dict:
    """Match every corpus post against the user, cluster, and open cases.

    One case per cluster. Re-running is safe: a cluster whose id already has a
    case for this user is skipped, so the demo never grows duplicate cases.
    """
    user = _get_user_or_404(payload.user_id)
    try:
        user_embedding = face.embedding_from_bytes(user["embedding"])
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    posts = feed.posts()
    candidates: list[dict] = []

    for post in posts:
        data = post["image_path"].read_bytes()
        try:
            embedding = _cached_embedding(post["image_path"], data)
        except face.FaceModelUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if embedding is None:
            continue  # no face in this post
        matched, score = face.match(
            user_embedding, embedding, threshold=config.FACE_MATCH_THRESHOLD
        )
        if not matched:
            continue
        candidates.append({"post": post, "data": data, "score": score})

    if not candidates:
        return {"new_cases": 0, "scanned": len(posts)}

    hashes = [cluster.pdq(candidate["data"]) for candidate in candidates]
    groups = cluster.cluster_union_find(hashes)

    existing_clusters = {
        case["cluster_id"] for case in db.list_cases(payload.user_id)
        if case.get("cluster_id")
    }

    new_cases = 0
    for members in groups:
        representative = candidates[members[0]]
        post = representative["post"]
        cluster_id = f"cluster-{post['id']}"
        if cluster_id in existing_clusters:
            continue

        post_signals = _cached_signals(post["image_path"], representative["data"])
        db.create_case(
            user_id=payload.user_id,
            platform=post["platform"],
            post_url=post["post_url"],
            face_score=float(representative["score"]),
            pdq_hash=hashes[members[0]].value.encode("ascii"),
            cluster_id=cluster_id,
            cluster_size=len(members),
            fake_score=post_signals["fake_score"],
            nsfw_score=post_signals["nsfw_score"],
            label_present=post["label_present"],
            intimate=post["intimate"],
        )
        existing_clusters.add(cluster_id)
        new_cases += 1

    return {"new_cases": new_cases, "scanned": len(posts)}
