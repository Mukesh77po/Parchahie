"""Clustering: reposts group together, a different picture does not.

The test images are generated in the test itself, so the suite is fully
synthetic and never needs the network or a model download.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageDraw

from app import cluster, config


def synthetic_image(seed: int, size: int = 512) -> Image.Image:
    """A picture with big, stable shapes (perceptual hashes hate noise)."""
    image = Image.new("RGB", (size, size), (18, 24, 46))
    draw = ImageDraw.Draw(image)
    if seed == 1:
        draw.rectangle([40, 40, 300, 300], fill=(240, 90, 60))
        draw.ellipse([220, 180, 470, 430], fill=(60, 190, 240))
        draw.rectangle([60, 380, 200, 470], fill=(250, 230, 120))
    else:
        draw.ellipse([30, 30, 250, 250], fill=(90, 220, 140))
        draw.rectangle([260, 60, 480, 200], fill=(210, 60, 200))
        draw.polygon([(80, 480), (300, 320), (470, 480)], fill=(250, 250, 250))
    return image


def encode(image: Image.Image, fmt: str = "PNG", **save_kwargs) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **save_kwargs)
    return buffer.getvalue()


def repost_of(image: Image.Image) -> bytes:
    """What a platform re-upload looks like: smaller and re-compressed."""
    resized = image.resize((320, 320), Image.Resampling.LANCZOS)
    return encode(resized, fmt="JPEG", quality=72)


def test_hamming_identity_and_symmetry():
    original = encode(synthetic_image(1))
    same = cluster.pdq(original)
    restamped = cluster.pdq(encode(synthetic_image(1)))
    assert cluster.hamming(same, same) == 0
    assert cluster.hamming(same, restamped) == 0
    assert cluster.hamming(same, restamped) == cluster.hamming(restamped, same)


def test_hash_shape_matches_algorithm():
    hashed = cluster.pdq(encode(synthetic_image(1)))
    if hashed.algo == "pdq":
        assert hashed.bits == 256
        assert len(hashed.value) == 64
    else:
        assert hashed.algo == "phash"
        assert hashed.bits == 64
        assert len(hashed.value) == 16


def test_two_reposts_share_a_cluster_and_a_different_image_does_not():
    original = synthetic_image(1)
    hashes = [
        cluster.pdq(encode(original)),
        cluster.pdq(repost_of(original)),
        cluster.pdq(encode(synthetic_image(2))),
    ]

    first_distance = cluster.hamming(hashes[0], hashes[1])
    other_distance = cluster.hamming(hashes[0], hashes[2])
    print(
        f"\nhash={hashes[0].algo} "
        f"repost distance={first_distance} <= {cluster.algo_max_distance(hashes[0].algo)}"
        f", different-image distance={other_distance}"
    )

    assert first_distance <= cluster.algo_max_distance(hashes[0].algo)
    assert other_distance > cluster.algo_max_distance(hashes[0].algo)

    groups = cluster.cluster_union_find(hashes)
    assert groups == [[0, 1], [2]]


def test_cluster_sizes_follow_the_groups():
    original = synthetic_image(1)
    hashes = [
        cluster.pdq(encode(original)),
        cluster.pdq(repost_of(original)),
        cluster.pdq(encode(synthetic_image(2))),
        cluster.pdq(encode(synthetic_image(2))),
    ]
    assert cluster.cluster_sizes(hashes) == [2, 2, 2, 2]


def test_empty_and_single_inputs():
    assert cluster.cluster_union_find([]) == []
    single = cluster.pdq(encode(synthetic_image(1)))
    assert cluster.cluster_union_find([single]) == [[0]]


def test_same_image_helper_uses_the_configured_thresholds():
    if cluster._pdq_available():
        expected = config.PDQ_MAX_DISTANCE
    else:
        expected = config.PHASH_MAX_DISTANCE
    hashed = cluster.pdq(encode(synthetic_image(1)))
    assert cluster.algo_max_distance(hashed.algo) == expected
    assert cluster.same_image(hashed, hashed) is True


def test_algorithm_mismatch_is_not_silently_compared():
    pdq_like = cluster.ImageHash("pdq", "0" * 64, 256)
    phash_like = cluster.ImageHash("phash", "0" * 16, 64)
    with pytest.raises(ValueError):
        cluster.hamming(pdq_like, phash_like)
    with pytest.raises(ValueError):
        cluster.cluster_union_find([pdq_like, phash_like])
    assert cluster.same_image(pdq_like, phash_like) is False
