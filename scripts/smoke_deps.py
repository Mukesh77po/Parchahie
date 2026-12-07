"""Print the version of every dependency the vision engine touches.

Run this first on a new Windows machine:

    python scripts/smoke_deps.py

Exit code 0 means the demo stack is complete. A missing *optional* package is
reported with the fallback that keeps the demo running, so this script is also
the answer to "what do we do if pdqhash or c2pa won't install?".
"""

from __future__ import annotations

import importlib
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (module name, pip name, what it is for, required?)
CHECKS = [
    ("numpy", "numpy", "arrays, cosine similarity", True),
    ("PIL", "pillow", "decode / resize images", True),
    ("cv2", "opencv-python", "image decode for InsightFace", True),
    ("insightface", "insightface", "face detection + 512-d embeddings", True),
    ("onnxruntime", "onnxruntime", "runs the local ONNX models on CPU", True),
    ("onnx", "onnx", "required by insightface", True),
    ("pdqhash", "pdqhash", "PDQ perceptual hash (256-bit)", False),
    ("imagehash", "ImageHash", "phash fallback (64-bit, 8/64)", False),
    ("c2pa", "c2pa-python", "read Content Credentials manifests", False),
    ("reportlab", "reportlab", "takedown notice PDF", True),
    ("fastapi", "fastapi", "HTTP API", True),
    ("uvicorn", "uvicorn", "ASGI server", True),
    ("pytest", "pytest", "tests", True),
]

FALLBACKS = {
    "pdqhash": (
        "pdqhash MISSING -> rule 10: app/cluster.py uses imagehash.phash with a\n"
        "           distance threshold of 8 out of 64 bits instead of 31 of 256."
    ),
    "c2pa": (
        "c2pa MISSING -> app/signals.py c2pa() returns None; label_present comes\n"
        "           from the corpus flag only. No prompt or UI may claim otherwise."
    ),
    "imagehash": (
        "imagehash MISSING -> no phash fallback. Install pdqhash or this package;\n"
        "           clustering cannot run with neither."
    ),
}


def module_version(module_name: str) -> str | None:
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:  # ImportError, DLL load failure, ...
        return f"MISSING ({type(exc).__name__}: {exc})"
    version = getattr(module, "__version__", None)
    if version is None:
        version = getattr(module, "version", None)
    if isinstance(version, tuple):
        version = ".".join(str(part) for part in version)
    return str(version) if version is not None else "(imports, no __version__)"


def main() -> int:
    print("=" * 72)
    print("Parchahi dependency smoke test")
    print(f"python {platform.python_version()}  |  {platform.system()} {platform.machine()}")
    print(f"interpreter: {sys.executable}")
    print(f"project:     {ROOT}")
    print("=" * 72)
    print(f"{'module':<16}{'pip package':<18}{'version':<34}status")
    print("-" * 72)

    missing_required: list[str] = []
    missing: dict[str, str] = {}

    for module_name, pip_name, purpose, required in CHECKS:
        version = module_version(module_name)
        ok = not version.startswith("MISSING")
        status = "OK" if ok else ("MISSING (required)" if required else "MISSING (optional)")
        if len(version) <= 32:
            print(f"{module_name:<16}{pip_name:<18}{version:<34}{status}")
        else:
            print(f"{module_name:<16}{pip_name:<18}{status}")
            print(f"{'':<34}{version}")
        if ok:
            print(f"{'':<16}{'':<18}{'-> ' + purpose}")
        if not ok:
            missing[module_name] = version
            if required:
                missing_required.append(module_name)

    if missing:
        print("\nFallbacks / fixes")
        print("-" * 72)
        for module_name in missing:
            note = FALLBACKS.get(module_name)
            if note:
                print(note)
            else:
                print(f"{module_name} MISSING -> pip install -r requirements.txt")

    print("\nWeight files (fetched once, online: python scripts/prefetch_models.py)")
    print("-" * 72)
    for label, relative in (
        ("buffalo_l face pack", "models/buffalo_l"),
        ("deepfake ViT", "models/deepfake/model.onnx"),
    ):
        target = ROOT / relative
        if target.is_dir():
            onnx_files = sorted(p.name for p in target.glob("*.onnx"))
            state = f"OK ({len(onnx_files)} onnx files)" if onnx_files else "EMPTY"
        elif target.is_file():
            state = f"OK ({target.stat().st_size / 1_048_576:.1f} MB)"
        else:
            state = "MISSING"
        print(f"{label:<22}{relative:<32}{state}")

    print()
    if missing_required:
        print(f"RESULT: FAIL - missing required: {', '.join(missing_required)}")
        return 1
    if missing:
        print(f"RESULT: OK with fallbacks - optional missing: {', '.join(missing)}")
        return 0
    print("RESULT: OK - all dependencies present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
