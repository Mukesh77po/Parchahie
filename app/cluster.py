"""Perceptual hashing and "same picture, many reposts" clustering.

Parchahi uses PDQ (256 bits) when the ``pdqhash`` package is available and
falls back to ``imagehash.phash`` (64 bits) otherwise. Per project rule 10 the
fallback threshold is 8/64 instead of 31/256.

Hashes are of the image bytes only. They are compared in memory and are never
sent anywhere.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Iterable, Sequence

from PIL import Image

from . import config

PDQ_BITS = 256
PHASH_BITS = 64


@dataclass(frozen=True)
class ImageHash:
    """A perceptual hash plus the algorithm that produced it."""

    algo: str  # "pdq" or "phash"
    value: str  # lower-case hex, zero padded to bits/4 characters
    bits: int

    def __str__(self) -> str:  # nice for logs and JSON payloads
        return self.value


def _pil(image_bytes: bytes) -> Image.Image:
    if not isinstance(image_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("pdq() expects raw image bytes")
    image = Image.open(io.BytesIO(bytes(image_bytes)))
    image.load()
    return image


def _to_hex(value: int, bits: int) -> str:
    return format(value & ((1 << bits) - 1), f"0{bits // 4}x")


def _pdq_available() -> bool:
    try:
        import pdqhash  # noqa: F401
    except Exception:
        return False
    return True


def pdq(image_bytes: bytes) -> ImageHash:
    """Hash image bytes with PDQ, or phash when pdqhash is not installed."""
    if _pdq_available():
        import pdqhash
        import numpy as np

        rgb = _pil(image_bytes).convert("RGB")
        array = np.asarray(rgb, dtype=np.uint8)
        hash_vector, _quality = pdqhash.compute(array)
        bits = np.asarray(hash_vector).astype(np.uint8).reshape(-1)
        if bits.size != PDQ_BITS:
            raise ValueError(f"Unexpected PDQ length: {bits.size}")
        value = int("".join(str(int(b)) for b in bits), 2)
        return ImageHash("pdq", _to_hex(value, PDQ_BITS), PDQ_BITS)

    import imagehash

    phash = imagehash.phash(_pil(image_bytes), hash_size=8)
    return ImageHash("phash", _to_hex(int(str(phash), 16), PHASH_BITS), PHASH_BITS)


def algo_max_distance(algo: str) -> int:
    """The distance budget that belongs to a hash algorithm."""
    if algo == "pdq":
        return config.PDQ_MAX_DISTANCE
    if algo == "phash":
        return config.PHASH_MAX_DISTANCE
    raise ValueError(f"Unknown hash algorithm: {algo!r}")


def hamming(a: ImageHash, b: ImageHash) -> int:
    """Bit distance between two hashes of the same algorithm."""
    if isinstance(a, str):
        a = ImageHash("pdq", a, PDQ_BITS)  # convenience for bare hex strings
    if isinstance(b, str):
        b = ImageHash("pdq", b, PDQ_BITS)
    if a.algo != b.algo:
        raise ValueError(f"Cannot compare {a.algo} with {b.algo}")
    return bin(int(a.value, 16) ^ int(b.value, 16)).count("1")


def same_image(a: ImageHash, b: ImageHash, max_distance: int | None = None) -> bool:
    """True when two hashes are within the algorithm's distance budget."""
    if a.algo != b.algo:
        return False
    if max_distance is None:
        max_distance = algo_max_distance(a.algo)
    return hamming(a, b) <= max_distance


def cluster_union_find(
    hashes: Sequence[ImageHash], max_distance: int | None = None
) -> list[list[int]]:
    """Group indices whose hashes are within ``max_distance`` (union-find).

    Single linkage: reposts chain together, so A~B and B~C puts all three in one
    cluster even if A and C are slightly further apart. Clusters and their
    members come back in a stable, sorted order so the demo is repeatable.
    """
    hashes = list(hashes)
    if not hashes:
        return []

    algos = {h.algo for h in hashes}
    if len(algos) > 1:
        raise ValueError(f"Mixed hash algorithms in one batch: {sorted(algos)}")
    if max_distance is None:
        max_distance = algo_max_distance(hashes[0].algo)

    parent = list(range(len(hashes)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[max(root_left, root_right)] = min(root_left, root_right)

    for i in range(len(hashes)):
        for j in range(i + 1, len(hashes)):
            if hamming(hashes[i], hashes[j]) <= max_distance:
                union(i, j)

    groups: dict[int, list[int]] = {}
    for index in range(len(hashes)):
        groups.setdefault(find(index), []).append(index)

    return sorted((sorted(members) for members in groups.values()), key=lambda m: m[0])


def cluster_sizes(hashes: Iterable[ImageHash], **kwargs) -> list[int]:
    """Cluster size per hash, in input order. Handy for ``cluster_size``."""
    items = list(hashes)
    clusters = cluster_union_find(items, **kwargs)
    sizes = [1] * len(items)
    for members in clusters:
        for index in members:
            sizes[index] = len(members)
    return sizes
