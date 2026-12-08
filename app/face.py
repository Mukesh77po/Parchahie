"""Face embedding, enrollment and matching.

Plain Python functions, CPU only, local ONNX weights. No network access at
runtime: the weights are downloaded once by ``scripts/prefetch_models.py`` into
``<repo>/models/buffalo_l`` and loaded from there.

PRIVACY: every function here works on bytes held in memory. Nothing is written
to disk, no image is logged, and no image, embedding or enrolled name is ever
handed to a model that talks to a network.
"""

from __future__ import annotations

import threading
import warnings
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from . import config

# scikit-image 0.26 deprecates `estimate`, which InsightFace still calls
# internally. The call works unchanged, so keep the one-line FutureWarning out
# of the demo startup and test output.
warnings.filterwarnings(
    "ignore",
    message=r"`estimate` is deprecated.*",
    category=FutureWarning,
)

_model_lock = threading.Lock()
_face_app = None


class FaceModelUnavailable(RuntimeError):
    """The local face model is missing or could not be loaded."""


def _models_root() -> str:
    """InsightFace resolves weights as ``<root>/models/buffalo_l``."""
    models_dir = getattr(config, "MODELS_DIR", None)
    if models_dir is not None:
        return str(models_dir.parent)
    return str(config.ROOT_DIR)


def model_dir() -> Path:
    models_dir = getattr(config, "MODELS_DIR", None)
    if models_dir is None:
        models_dir = config.ROOT_DIR / "models"
    return Path(models_dir) / "buffalo_l"


def model_is_available() -> bool:
    """True if the buffalo_l ONNX files are already on disk."""
    directory = model_dir()
    if not directory.is_dir():
        return False
    return bool(list(directory.glob("*.onnx")))


def _session_options():
    """See app/onnx_session.py: quiet, CPU-only, thread-capped."""
    from .onnx_session import session_options

    return session_options()


def _get_app():
    """Build the InsightFace pipeline exactly once (it takes ~2s to load)."""
    global _face_app
    if _face_app is not None:
        return _face_app
    with _model_lock:
        if _face_app is not None:
            return _face_app
        if not model_is_available():
            raise FaceModelUnavailable(
                "Face model weights not found in "
                f"{model_dir()}. Run: python scripts/prefetch_models.py"
            )
        try:
            from insightface.app import FaceAnalysis
        except ImportError as exc:  # pragma: no cover - environment problem
            raise FaceModelUnavailable(
                "insightface is not installed. Run: pip install -r requirements.txt"
            ) from exc

        app = FaceAnalysis(
            name="buffalo_l",
            root=_models_root(),
            # Force CPU: the Azure provider can appear first in some
            # onnxruntime builds and silently sends tensors over the network.
            providers=["CPUExecutionProvider"],
            sess_options=_session_options(),
            # We only need boxes + 512-d embeddings. Skipping the landmark and
            # gender/age models removes 3 of 5 ONNX graphs and roughly halves
            # the per-face cost on CPU.
            allowed_modules=["detection", "recognition"],
        )
        # ctx_id=-1 is CPU. The demo must work on any laptop with no GPU.
        app.prepare(ctx_id=-1, det_size=(640, 640))
        _face_app = app
        return _face_app


def decode_bgr(image_bytes: bytes) -> np.ndarray:
    """Decode encoded image bytes to a BGR uint8 array, in memory only."""
    if not isinstance(image_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("embed() expects raw image bytes")
    buffer = np.frombuffer(bytes(image_bytes), dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode image bytes")
    return image


def _largest_face(faces):
    """Pick the most prominent face when a post has several people in it."""
    if not faces:
        return None

    def area(face) -> float:
        box = np.asarray(face.bbox, dtype=float)
        return float(max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1]))

    return max(faces, key=area)


def _l2_normalise(vector: np.ndarray) -> np.ndarray:
    vector = np.asarray(vector, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vector))
    if norm <= 0.0:
        raise ValueError("Cannot normalise a zero-length embedding")
    return vector / norm


def embed(image_bytes: bytes) -> np.ndarray | None:
    """Return a 512-d L2-normalised face embedding, or None if there is no face.

    Raises FaceModelUnavailable if the weights are missing, so a broken install
    is loud instead of silently rejecting every real user.
    """
    image = decode_bgr(image_bytes)
    app = _get_app()
    faces = app.get(image)
    face = _largest_face(faces)
    if face is None:
        return None

    normed = getattr(face, "normed_embedding", None)
    if normed is not None:
        return _l2_normalise(normed)
    return _l2_normalise(face.embedding)


def count_faces(image_bytes: bytes) -> int:
    """Count detectable faces in memory, without producing an embedding.

    Used by the optional online check to enforce "one person per check". The
    image is decoded, inspected and discarded. Nothing is written to disk and
    no embedding is returned or stored.
    """
    image = decode_bgr(image_bytes)
    app = _get_app()
    return len(app.get(image))


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two embeddings (both sides normalised)."""
    if a is None or b is None:
        raise TypeError(
            "similarity() needs two embeddings; got None. "
            "embed() returns None when no face was found."
        )
    left = np.asarray(a, dtype=np.float64).reshape(-1)
    right = np.asarray(b, dtype=np.float64).reshape(-1)
    if left.shape != right.shape:
        raise ValueError(f"Embedding shapes differ: {left.shape} vs {right.shape}")
    left_norm = float(np.linalg.norm(left))
    right_norm = float(np.linalg.norm(right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    score = float(np.dot(left / left_norm, right / right_norm))
    # Floating point can drift a hair outside [-1, 1].
    return max(-1.0, min(1.0, score))


def match(
    user_embedding: np.ndarray,
    face_embedding: np.ndarray,
    threshold: float = config.FACE_MATCH_THRESHOLD,
) -> tuple[bool, float]:
    """Decide whether a face belongs to the user.

    Documented boundary: the match is inclusive, i.e. it returns True when
    ``score >= threshold``. A score exactly on the threshold counts as a match.
    """
    score = similarity(user_embedding, face_embedding)
    return (score >= threshold, score)


def enroll_embedding(
    images: Sequence[bytes],
    loo_threshold: float = config.ENROLL_LOO_THRESHOLD,
) -> tuple[np.ndarray | None, bool]:
    """Average 3-5 enrollment photos into one L2-normalised embedding.

    Returns ``(embedding, True)`` when every photo agrees with the others
    (leave-one-out cosine >= ``loo_threshold``), otherwise ``(None, False)``.

    Leave-one-out is what catches "three photos of three different people":
    each photo is compared against the mean of the *other* photos, so one
    consistent cluster is required, not merely 3 usable faces.

    Images are read from memory and discarded. Nothing is written to disk.
    """
    if len(images) < 3 or len(images) > 5:
        raise ValueError(
            f"Enrollment needs 3 to 5 images, got {len(images)}"
        )

    embeddings: list[np.ndarray] = []
    for image_bytes in images:
        vector = embed(image_bytes)
        if vector is None:
            return (None, False)
        embeddings.append(vector)

    stacked = np.stack(embeddings, axis=0)

    for index in range(stacked.shape[0]):
        others = np.delete(stacked, index, axis=0).mean(axis=0)
        others = _l2_normalise(others)
        score = float(np.dot(stacked[index], others))
        if score < loo_threshold:
            return (None, False)

    return (_l2_normalise(stacked.mean(axis=0)), True)


def embedding_to_bytes(embedding: np.ndarray) -> bytes:
    """Serialise for the ``users.embedding`` BLOB column (float32, 2048 bytes)."""
    return np.asarray(embedding, dtype=np.float32).reshape(-1).tobytes()


def warmup() -> bool:
    """Load the weights and run one tiny forward pass.

    Loading buffalo_l costs ~15s on a slow laptop and the first inference adds
    more. Doing it at startup keeps the 90-second demo snappy. Returns False if
    the model is not installed instead of raising.
    """
    try:
        app = _get_app()
    except FaceModelUnavailable:
        return False
    app.get(np.zeros((320, 320, 3), dtype=np.uint8))
    return True
def embedding_from_bytes(blob: bytes) -> np.ndarray:
    """Read a 512-d float32 embedding back out of the users table."""
    vector = np.frombuffer(bytes(blob), dtype=np.float32).reshape(-1)
    if vector.size != 512:
        raise ValueError(f"Expected a 512-d embedding, got {vector.size}")
    return _l2_normalise(vector)
