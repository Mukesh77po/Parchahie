"""Fetch the model weights once, while online.

    python scripts/prefetch_models.py           # download anything missing
    python scripts/prefetch_models.py --check   # report only, never downloads
    python scripts/prefetch_models.py --force   # re-download

Weights land in <repo>/models and are read from there at runtime. After this
script has run, the whole demo works offline: no model downloads, no network
calls, no Hugging Face login.

Two artifacts:
  models/buffalo_l/        InsightFace buffalo_l pack (detection + w600k_r50
                           recognition, 512-d embeddings)
  models/deepfake/         ViT image classifier (prithivMLmods
                           Deep-Fake-Detector-v2-Model, exported to ONNX)
"""

from __future__ import annotations

import argparse
import shutil
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
FACE_DIR = MODELS_DIR / "buffalo_l"
DEEPFAKE_DIR = MODELS_DIR / "deepfake"

FACE_PACK = "buffalo_l"
FACE_PACK_URL = (
    "https://github.com/deepinsight/insightface/releases/download/"
    f"model-zoo/{FACE_PACK}.zip"
)

DEEPFAKE_REPO = "onnx-community/Deep-Fake-Detector-v2-Model-ONNX"
HF_BASE = f"https://huggingface.co/{DEEPFAKE_REPO}/resolve/main"
# We ship the int8 export as models/deepfake/model.onnx. It is 83 MB instead of
# 328 MB, loads in ~3s instead of ~12s and runs ~1.7x faster on CPU, with
# logits that track the fp32 model closely. That matters for a live demo.
DEEPFAKE_FILES = {
    "onnx/model_int8.onnx": DEEPFAKE_DIR / "model.onnx",
    "config.json": DEEPFAKE_DIR / "config.json",
}


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def download(url: str, destination: Path, force: bool = False) -> None:
    """Stream a URL to disk with a simple progress line."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0 and not force:
        print(f"  = {destination.relative_to(ROOT)} already present "
              f"({human(destination.stat().st_size)})")
        return

    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "parchahi-prefetch/1.0"})
    print(f"  > {url}")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            with temporary.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        percent = 100.0 * downloaded / total
                        sys.stdout.write(
                            f"\r    {human(downloaded)} / {human(total)} "
                            f"({percent:5.1f}%)"
                        )
                        sys.stdout.flush()
        sys.stdout.write("\r" + " " * 60 + "\r")
        temporary.replace(destination)
        print(f"    saved {destination.relative_to(ROOT)} "
              f"({human(destination.stat().st_size)})")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Download failed for {url}: {exc}") from exc


def face_pack_present() -> bool:
    return FACE_DIR.is_dir() and any(FACE_DIR.glob("*.onnx"))


def deepfake_present() -> bool:
    return all(path.is_file() and path.stat().st_size > 0
               for path in DEEPFAKE_FILES.values())


def fetch_face_pack(force: bool) -> None:
    print("[1/2] InsightFace buffalo_l")
    if face_pack_present() and not force:
        files = sorted(p.name for p in FACE_DIR.glob("*.onnx"))
        print(f"  = models/buffalo_l already present ({', '.join(files)})")
        return

    if force and FACE_DIR.exists():
        shutil.rmtree(FACE_DIR)

    # Prefer insightface's own downloader: it knows the current release tag.
    try:
        from insightface.utils.storage import download as zoo_download

        print("  > using insightface model zoo downloader")
        zoo_download("models", FACE_PACK, force=force, root=str(ROOT))
    except Exception as exc:
        print(f"  ! insightface downloader failed ({type(exc).__name__}: {exc})")
        print("  > falling back to direct zip download")
        archive = MODELS_DIR / f"{FACE_PACK}.zip"
        download(FACE_PACK_URL, archive, force=True)
        FACE_DIR.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(FACE_DIR)
        archive.unlink(missing_ok=True)

    if not face_pack_present():
        raise RuntimeError(
            f"buffalo_l download finished but no .onnx files are in {FACE_DIR}"
        )
    print(f"    ready: {', '.join(sorted(p.name for p in FACE_DIR.glob('*.onnx')))}")


def fetch_deepfake_model(force: bool) -> None:
    print(f"[2/2] Deepfake classifier ({DEEPFAKE_REPO})")
    if deepfake_present() and not force:
        print("  = models/deepfake already present "
              f"({human((DEEPFAKE_DIR / 'model.onnx').stat().st_size)})")
        return
    for remote, local in DEEPFAKE_FILES.items():
        download(f"{HF_BASE}/{remote}", local, force=force)
    if not deepfake_present():
        raise RuntimeError("Deepfake model files are incomplete after download")


def verify() -> None:
    """Load both ONNX graphs so a corrupt download fails here, not mid-demo."""
    import onnxruntime

    print("\nVerifying ONNX graphs")
    face_model = FACE_DIR / "w600k_r50.onnx"
    if not face_model.is_file():
        candidates = sorted(FACE_DIR.glob("*.onnx"))
        if not candidates:
            raise RuntimeError("No face recognition model to verify")
        face_model = candidates[0]
    for path in (face_model, DEEPFAKE_DIR / "model.onnx"):
        session = onnxruntime.InferenceSession(
            str(path), providers=["CPUExecutionProvider"]
        )
        shape = session.get_inputs()[0].shape
        print(f"  OK {path.relative_to(ROOT)}  input={shape}")


def report() -> None:
    print(f"models dir: {MODELS_DIR}")
    if face_pack_present():
        print(f"  [OK]      buffalo_l  ({len(list(FACE_DIR.glob('*.onnx')))} onnx files)")
    else:
        print("  [MISSING] models/buffalo_l")
    if deepfake_present():
        size = (DEEPFAKE_DIR / "model.onnx").stat().st_size
        print(f"  [OK]      deepfake   ({human(size)})")
    else:
        print("  [MISSING] models/deepfake/model.onnx")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch Parchahi model weights once.")
    parser.add_argument("--check", action="store_true",
                        help="only report what is present, download nothing")
    parser.add_argument("--force", action="store_true",
                        help="re-download even if the files already exist")
    args = parser.parse_args()

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    if args.check:
        report()
        return 0 if (face_pack_present() and deepfake_present()) else 1

    print(f"Parchahi model prefetch -> {MODELS_DIR}\n")
    try:
        fetch_face_pack(args.force)
        fetch_deepfake_model(args.force)
        verify()
    except Exception as exc:
        print(f"\nFAILED: {exc}")
        print("The demo still starts, but face matching or the deepfake signal "
              "will report 'unavailable' instead of a number.")
        return 1

    print("\nAll weights ready. The demo now runs fully offline.")
    report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
