"""Central configuration for Parchahi.

Every tunable value lives here.  The legal engine imports these values at call
time so tests can monkeypatch a threshold without rebuilding the module.

The path helpers and ORT thread setting are kept from A's Part 1A config so the
vision modules continue to work unchanged.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = ROOT_DIR
DATA_DIR = ROOT_DIR / "data"

# --- Matching / hashing thresholds (shared header values, do not drift) ------
FACE_MATCH_THRESHOLD = 0.30
ENROLL_LOO_THRESHOLD = 0.30
PDQ_MAX_DISTANCE = 31  # out of 256 bits
PHASH_MAX_DISTANCE = 8  # out of 64 bits (fallback when pdqhash is missing)

# --- Signal thresholds -------------------------------------------------------
# There is no NSFW model in this build, so nsfw_score is always None.
NSFW_THRESHOLD = 0.60
FAKE_THRESHOLD = 0.65

# --- Runtime performance -----------------------------------------------------
# ONNX Runtime thread count for the local CPU models. This laptop throttles
# under many threads; 4 measured fastest and steadiest.
ORT_INTRA_OP_THREADS = 4

# --- Paths -------------------------------------------------------------------
MODELS_DIR = ROOT_DIR / "models"
FACE_MODEL_DIR = MODELS_DIR / "buffalo_l"
DEEPFAKE_MODEL_DIR = MODELS_DIR / "deepfake"
DEEPFAKE_MODEL_PATH = DEEPFAKE_MODEL_DIR / "model.onnx"
DEEPFAKE_MODEL_CONFIG_PATH = DEEPFAKE_MODEL_DIR / "config.json"
CORPUS_PATH = ROOT_DIR / "app" / "demo" / "corpus.json"
PDF_DIR = DATA_DIR / "pdfs"
WEB_DIST_DIR = ROOT_DIR / "web" / "dist"

_db_override = os.environ.get("PARCHAHI_DB_PATH")
DB_PATH = Path(_db_override).expanduser() if _db_override else DATA_DIR / "netra.db"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# There is no real submission path anywhere in this prototype.
DRY_RUN = _env_bool("DRY_RUN", True)

# --- Optional online reverse-image check (OFF by default) --------------------
# When false, /online/check returns 403 and the Watch panel stays hidden. The
# status probe stays readable so the UI knows to hide it. This is the only
# feature that can use the network, and it never scrapes: one official provider
# behind a key. The offline demo ignores it entirely.
ONLINE_CHECK = _env_bool("ONLINE_CHECK", False)

# Hard cap per process, per rolling hour. There is no bulk or batch endpoint.
ONLINE_RATE_LIMIT = 5
