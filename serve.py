"""Start Parchahi:  python serve.py

Three steps, all with plain, readable failures:
  1. check that the model weights are on disk (they are never fetched at runtime)
  2. build the frontend into web/dist if it is missing
  3. hand over to uvicorn

No shell scripts, no symlinks, Windows-friendly.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FACE_DIR = ROOT / "models" / "buffalo_l"
DEEPFAKE_MODEL = ROOT / "models" / "deepfake" / "model.onnx"
WEB_DIR = ROOT / "web"
WEB_DIST = WEB_DIR / "dist"

MIN_PYTHON = (3, 10)


def fail(message: str, hint: str | None = None) -> int:
    print("\nParchahi cannot start.\n")
    print(message)
    if hint:
        print(f"\n{hint}")
    return 1


def check_python() -> int | None:
    if sys.version_info < MIN_PYTHON:
        return fail(
            f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ is required, "
            f"this is {sys.version.split()[0]} ({sys.executable})."
        )
    return None


def check_weights() -> int | None:
    """Clear, actionable message instead of a stack trace on stage."""
    missing: list[str] = []
    if not FACE_DIR.is_dir() or not list(FACE_DIR.glob("*.onnx")):
        missing.append("models/buffalo_l/  (face detection + embeddings)")
    if not DEEPFAKE_MODEL.is_file():
        missing.append("models/deepfake/model.onnx  (deepfake signal)")
    if not missing:
        return None

    details = "\n".join(f"  - {item}" for item in missing)
    return fail(
        "Model weights are missing:\n\n"
        f"{details}\n\n"
        "The runtime never downloads weights. Fetch them once, while online:\n\n"
        "    python scripts/prefetch_models.py\n\n"
        "Then run 'python scripts/prefetch_models.py --check' to confirm, and "
        "start the demo again.",
        "After the prefetch, the whole demo runs offline.",
    )


def _npm_command() -> str | None:
    for candidate in ("npm.cmd", "npm"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def build_frontend() -> int | None:
    """Build web/dist when it is missing. Only blocks if a build is impossible."""
    if (WEB_DIST / "index.html").is_file():
        return None

    package_json = WEB_DIR / "package.json"
    if not package_json.is_file():
        print(
            "! web/dist is missing and web/package.json does not exist yet "
            "(the frontend is another owner's part).\n"
            "  Serving the API only; screens will not load."
        )
        return None

    npm = _npm_command()
    if npm is None:
        print(
            "! web/dist is missing and npm was not found on PATH.\n"
            "  Install Node.js, or run 'npm run build' inside web/ by hand.\n"
            "  Serving the API only; screens will not load."
        )
        return None

    print("web/dist is missing - building the frontend (this can take a minute)")
    for command in ([npm, "install"], [npm, "run", "build"]):
        print(f"  $ {' '.join(Path(part).name if i == 0 else part for i, part in enumerate(command))}")
        completed = subprocess.run(command, cwd=str(WEB_DIR))
        if completed.returncode != 0:
            return fail(
                f"Frontend build failed: {' '.join(command)} "
                f"exited with {completed.returncode}.",
                "Fix the frontend build, or serve the API alone for now.",
            )

    if not (WEB_DIST / "index.html").is_file():
        return fail(
            "npm finished but web/dist/index.html is still missing.",
            "Check the build output in web/vite.config.* (the build target).",
        )
    print("  frontend ready: web/dist")
    return None


def warm_up_models() -> None:
    """Load the weights and run one dummy inference, so image #1 is not slow."""
    try:
        from app import face, signals
    except Exception as exc:  # never block startup on a vision import problem
        print(f"! could not import the vision modules ({exc}); starting anyway")
        return

    import time

    print("Loading local models (the slow bit of startup; nothing leaves this machine)")
    started = time.time()
    face_ready = face.warmup()
    deepfake_ready = signals.warmup()
    print(
        f"  face model:     {'ready' if face_ready else 'UNAVAILABLE'}\n"
        f"  deepfake model: {'ready' if deepfake_ready else 'UNAVAILABLE'}\n"
        f"  loaded in {time.time() - started:.1f}s"
    )


def main() -> int:
    if (problem := check_python()) is not None:
        return problem
    if (problem := check_weights()) is not None:
        return problem

    try:
        import uvicorn
    except ImportError:
        return fail(
            "uvicorn is not installed.",
            "Run: pip install -r requirements.txt",
        )

    try:
        import app.config as config
    except ImportError as exc:
        return fail(
            f"Cannot import app.config ({exc}).",
            "Run this from the repository root: python serve.py",
        )

    if (problem := build_frontend()) is not None:
        return problem

    try:
        import app.main  # noqa: F401
    except ModuleNotFoundError as exc:
        if exc.name in {"app.main", "app"} or str(exc).startswith("app"):
            return fail(
                "app/main.py is not available yet (it is the B part of the repo).",
                "Merge the B branch, or run the API once app/main.py exists.",
            )
        return fail(f"app.main failed to import: {exc}",
                    "Run: pip install -r requirements.txt")

    dry_run = getattr(config, "DRY_RUN", True)
    host = os.environ.get("PARCHAHI_HOST", "127.0.0.1")
    port = int(os.environ.get("PARCHAHI_PORT", os.environ.get("PORT", "8000")))

    warm_up_models()

    print("=" * 64)
    print("Parchahi")
    print(f"  DRY_RUN = {dry_run}  (nothing is ever filed for real)")
    online_check = bool(getattr(config, "ONLINE_CHECK", False))
    print(
        f"  ONLINE_CHECK = {online_check}  "
        "(optional reverse-image check; off means nothing is sent)"
    )
    print(f"  http://{host}:{port}")
    print("=" * 64)

    uvicorn.run("app.main:app", host=host, port=port, reload=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
