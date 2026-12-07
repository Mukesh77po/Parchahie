"""Detection signals: C2PA provenance, deepfake score, NSFW score.

Everything here returns ``None`` when the underlying model is not installed.
None means "we do not know". We never guess, and we never turn a missing model
into a fake-looking number, because the user's confirmation is the decision and
a fabricated score would poison it.
"""

from __future__ import annotations

import io
import json
import threading
from pathlib import Path

import numpy as np
from PIL import Image

from . import config

_IMAGE_SIZE = 224
_IMAGE_MEAN = 0.5
_IMAGE_STD = 0.5

_deepfake_lock = threading.Lock()
_deepfake_session = None
_deepfake_fake_index = 1
_deepfake_checked = False


# --------------------------------------------------------------------------- #
# C2PA (read-only)
# --------------------------------------------------------------------------- #
def c2pa(image_path) -> bool | None:
    """Does this file carry a C2PA / Content Credentials manifest?

    Read-only: we never sign, strip or rewrite a manifest. Returns None when the
    ``c2pa`` package is not available, so callers can fall back to the corpus's
    own ``label_present`` flag.
    """
    try:
        import c2pa as c2pa_module
    except Exception:
        return None

    path = Path(image_path)
    if not path.is_file():
        return None

    reader = None
    try:
        reader = c2pa_module.Reader(str(path))
        manifest = reader.get_active_manifest()
        if manifest is not None:
            return True
        # A readable file with no credentials is a genuine "no".
        json.loads(reader.json())
        return False
    except Exception as exc:
        message = str(exc).lower()
        if any(
            hint in message
            for hint in ("no manifest", "manifest not found", "jumbf", "not found")
        ):
            return False
        # Unreadable/unsupported file or unsupported library build: unknown.
        return None
    finally:
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass


# --------------------------------------------------------------------------- #
# Deepfake classifier (local ONNX)
# --------------------------------------------------------------------------- #
def _deepfake_model_path() -> Path:
    configured = getattr(config, "DEEPFAKE_MODEL_PATH", None)
    if configured is not None:
        return Path(configured)
    return config.ROOT_DIR / "models" / "deepfake" / "model.onnx"


def deepfake_model_is_available() -> bool:
    return _deepfake_model_path().is_file()


def _label_index() -> int:
    """Find which output column means "deepfake" from the model's config.json."""
    configured = getattr(config, "DEEPFAKE_MODEL_CONFIG_PATH", None)
    if configured is None:
        configured = _deepfake_model_path().parent / "config.json"
    try:
        data = json.loads(Path(configured).read_text(encoding="utf-8"))
    except Exception:
        return 1
    id2label = data.get("id2label") or {}
    for key, label in id2label.items():
        if "fake" in str(label).lower():
            try:
                return int(key)
            except (TypeError, ValueError):
                continue
    return 1


def _get_deepfake_session():
    """Load the ONNX session once. Returns None if onnxruntime or weights miss."""
    global _deepfake_session, _deepfake_checked, _deepfake_fake_index
    if _deepfake_checked:
        return _deepfake_session
    with _deepfake_lock:
        if _deepfake_checked:
            return _deepfake_session
        _deepfake_checked = True
        path = _deepfake_model_path()
        if not path.is_file():
            return None
        try:
            from .onnx_session import create_session

            _deepfake_session = create_session(path)
            _deepfake_fake_index = _label_index()
        except Exception:
            _deepfake_session = None
        return _deepfake_session


def _prepare_input(image_bytes: bytes) -> np.ndarray:
    """ViT preprocessing: RGB, 224x224 bicubic, /255, mean=std=0.5, CHW."""
    image = Image.open(io.BytesIO(bytes(image_bytes)))
    image.load()
    image = image.convert("RGB").resize(
        (_IMAGE_SIZE, _IMAGE_SIZE), Image.Resampling.BICUBIC
    )
    array = np.asarray(image, dtype=np.float32) / 255.0
    array = (array - _IMAGE_MEAN) / _IMAGE_STD
    return array.transpose(2, 0, 1)[None, ...]


def deepfake_score(image_bytes: bytes) -> float | None:
    """Probability that the image is synthetic, or None if no model is present.

    Detector output is one signal only. It never confirms a case on its own.
    """
    session = _get_deepfake_session()
    if session is None:
        return None
    try:
        inputs = _prepare_input(image_bytes)
        input_name = session.get_inputs()[0].name
        outputs = session.run(None, {input_name: inputs})
    except Exception:
        return None

    logits = np.asarray(outputs[0], dtype=np.float64).reshape(-1)
    if logits.size == 0:
        return None
    if logits.size == 1:  # sigmoid-style single logit
        return float(1.0 / (1.0 + np.exp(-logits[0])))
    logits = logits - logits.max()
    probabilities = np.exp(logits) / np.exp(logits).sum()
    index = _deepfake_fake_index if _deepfake_fake_index < probabilities.size else -1
    return float(probabilities[index])


# --------------------------------------------------------------------------- #
# Combined harm signals
# --------------------------------------------------------------------------- #
def nsfw_model_is_available() -> bool:
    """There is no NSFW model in this build, so this is always False."""
    return False


def warmup() -> bool:
    """Load the deepfake session and run one dummy image. False if unavailable."""
    session = _get_deepfake_session()
    if session is None:
        return False
    dummy = np.zeros((1, 3, _IMAGE_SIZE, _IMAGE_SIZE), dtype=np.float32)
    session.run(None, {session.get_inputs()[0].name: dummy})
    return True


def harm_signals(
    image_bytes: bytes | None = None,
    *,
    image_path: str | Path | None = None,
) -> dict:
    """Collect the non-face signals for a candidate post.

    ``nsfw_score`` stays None: no NSFW model is shipped, and inventing a
    skin-tone heuristic would be worse than saying "unknown". The corpus's own
    ``intimate`` flag is what the demo uses (and it is only ever a hint -- the
    user's confirmation decides).
    """
    return {
        "nsfw_score": None,
        "fake_score": deepfake_score(image_bytes) if image_bytes else None,
        "c2pa_present": c2pa(image_path) if image_path is not None else None,
        "nsfw_model_available": nsfw_model_is_available(),
        "deepfake_model_available": deepfake_model_is_available(),
    }
