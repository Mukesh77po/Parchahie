"""Matching behaviour on synthetic vectors, plus a real-numbers report.

The assertions use hand-built unit vectors so they never depend on a photo, a
model download or a face detector version. The final test only prints, so it
cannot fail the suite on a machine without the weights.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from app import config, face

DIMENSIONS = 512


def unit_pair(cosine: float) -> tuple[np.ndarray, np.ndarray]:
    """Two unit vectors whose cosine similarity is exactly ``cosine``."""
    if not -1.0 <= cosine <= 1.0:
        raise ValueError("cosine must be in [-1, 1]")
    angle = math.acos(cosine)
    a = np.zeros(DIMENSIONS, dtype=np.float32)
    b = np.zeros(DIMENSIONS, dtype=np.float32)
    a[0] = 1.0
    b[0] = math.cos(angle)
    b[1] = math.sin(angle)
    return a, b


def test_similarity_of_known_pair_is_075():
    a, b = unit_pair(0.75)
    assert face.similarity(a, b) == pytest.approx(0.75, abs=1e-6)


def test_cosine_075_matches():
    a, b = unit_pair(0.75)
    matched, score = face.match(a, b)
    assert score == pytest.approx(0.75, abs=1e-6)
    assert matched is True
    assert score > config.FACE_MATCH_THRESHOLD


def test_cosine_020_does_not_match():
    a, b = unit_pair(0.20)
    matched, score = face.match(a, b)
    assert score == pytest.approx(0.20, abs=1e-6)
    assert matched is False
    assert score < config.FACE_MATCH_THRESHOLD


def test_threshold_boundary_is_inclusive():
    """match() returns True at exactly the threshold: score >= threshold."""
    a, b = unit_pair(config.FACE_MATCH_THRESHOLD)
    score = face.similarity(a, b)
    matched, _ = face.match(a, b, threshold=score)
    assert matched is True

    # A hair above the score must not match, a hair below must.
    assert face.match(a, b, threshold=score + 1e-6)[0] is False
    assert face.match(a, b, threshold=score - 1e-6)[0] is True


def test_similarity_is_symmetric_and_bounded():
    a, b = unit_pair(-0.42)
    assert face.similarity(a, b) == pytest.approx(face.similarity(b, a))
    assert face.similarity(a, b) == pytest.approx(-0.42, abs=1e-6)
    assert face.similarity(a, a) == pytest.approx(1.0, abs=1e-6)


def test_similarity_rejects_mismatched_shapes():
    with pytest.raises(ValueError):
        face.similarity(np.ones(512, dtype=np.float32), np.ones(128, dtype=np.float32))


def test_blob_round_trip():
    a, _ = unit_pair(1.0)
    restored = face.embedding_from_bytes(face.embedding_to_bytes(a))
    assert restored.shape == (DIMENSIONS,)
    assert float(np.linalg.norm(restored)) == pytest.approx(1.0, abs=1e-6)
    assert face.similarity(a, restored) == pytest.approx(1.0, abs=1e-6)


# --------------------------------------------------------------------------- #
# Report only: real numbers from the demo corpus. Never asserted.
# --------------------------------------------------------------------------- #
def test_print_demo_corpus_similarities(capsys):
    if not face.model_is_available():
        pytest.skip("face weights missing (run scripts/prefetch_models.py)")

    from app import feed

    try:
        posts = feed.posts()
    except FileNotFoundError:
        pytest.skip("no demo corpus yet")

    embeddings = []
    for post in posts:
        image_path = post["image_path"]
        if not image_path.is_file():
            continue
        try:
            embedding = face.embed(image_path.read_bytes())
        except face.FaceModelUnavailable:
            pytest.skip("face model unavailable")
        if embedding is not None:
            embeddings.append((post.get("id", image_path.name), embedding))

    if len(embeddings) < 2:
        pytest.skip("fewer than two demo images with a detectable face")

    lines = ["Demo corpus similarities (informational, not asserted):"]
    for i in range(len(embeddings)):
        for j in range(i + 1, len(embeddings)):
            name_a, emb_a = embeddings[i]
            name_b, emb_b = embeddings[j]
            score = face.similarity(emb_a, emb_b)
            verdict = "match" if score >= config.FACE_MATCH_THRESHOLD else "no match"
            lines.append(f"  {name_a:<24} vs {name_b:<24} {score:+.4f}  {verdict}")
    print("\n".join(lines))
    capsys.readouterr()
