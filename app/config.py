"""Central configuration for Parchahi.

OWNER: B.

NOTE (A, Part 1A): this file did not exist when the vision engine was written, so
A created this TEMPORARY copy containing exactly the constants from the shared
project header. B's version replaces it on merge. The path helpers at the bottom
are the only additions; A's modules read them via ``getattr`` with a sane
fallback, so B may keep or move them.

Nothing in this project should hard-code a threshold, a deadline or a path:
it belongs here.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

# --- Matching / hashing thresholds (shared header values, do not drift) ------
FACE_MATCH_THRESHOLD = 0.30
ENROLL_LOO_THRESHOLD = 0.30
PDQ_MAX_DISTANCE = 31  # out of 256 bits
PHASH_MAX_DISTANCE = 8  # out of 64 bits (fallback when pdqhash is missing)

# --- Signal thresholds ------------------------------------------------------
# There is no NSFW model in this build, so nsfw_score is always None.
# NSFW_THRESHOLD is kept so B's code has one place to read it from.
NSFW_THRESHOLD = 0.60
FAKE_THRESHOLD = 0.65

# --- Runtime performance ----------------------------------------------------
# ONNX Runtime thread count for the local CPU models. This sandbox/laptop
# throttles hard under many threads, and 4 measured fastest and steadiest.
# B may keep or ignore this; A's modules read it with a fallback.
ORT_INTRA_OP_THREADS = 4

# --- Paths ------------------------------------------------------------------
MODELS_DIR = ROOT_DIR / "models"
FACE_MODEL_DIR = MODELS_DIR / "buffalo_l"
DEEPFAKE_MODEL_DIR = MODELS_DIR / "deepfake"
DEEPFAKE_MODEL_PATH = DEEPFAKE_MODEL_DIR / "model.onnx"
DEEPFAKE_MODEL_CONFIG_PATH = DEEPFAKE_MODEL_DIR / "config.json"
CORPUS_PATH = ROOT_DIR / "app" / "demo" / "corpus.json"
DB_PATH = ROOT_DIR / "parchahi.db"
WEB_DIST_DIR = ROOT_DIR / "web" / "dist"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# DRY_RUN defaults to true. There is no real submission path in this build;
# this flag only decides whether the demo pretends to file.
DRY_RUN = _env_bool("DRY_RUN", True)
