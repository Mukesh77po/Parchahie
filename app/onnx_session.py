"""One place for CPU-only ONNX Runtime sessions.

Both the face pipeline and the deepfake classifier run local CPU models, and
both need the same quiet, thread-capped configuration.
"""

from __future__ import annotations

from pathlib import Path

from . import config


def session_options():
    """Quiet, CPU-only ONNX Runtime options with a capped thread count."""
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.log_severity_level = 3  # warnings only; keep the demo console clean
    # Capping intra-op threads matters on a throttled laptop: letting ORT spawn
    # one thread per core made the same 112x112 forward pass ~10x slower.
    options.intra_op_num_threads = int(getattr(config, "ORT_INTRA_OP_THREADS", 4))
    options.inter_op_num_threads = 1
    return options


def create_session(model_path: str | Path):
    """Load an ONNX file on CPU. Raises if onnxruntime or the file is missing."""
    import onnxruntime as ort

    return ort.InferenceSession(
        str(model_path),
        sess_options=session_options(),
        providers=["CPUExecutionProvider"],
    )
