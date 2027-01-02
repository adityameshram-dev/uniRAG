
import logging
import os
import threading
import time

# Prevent Hugging Face network requests.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

logger = logging.getLogger(__name__)

_embedding_model = None
_embedding_model_pid: int | None = None
_model_lock = threading.Lock()

# BGE-M3 supports multilingual embeddings.
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIMENSION = 1024


def get_embedding_model():
    """Return a lazily-loaded, process-local, thread-safe BGE-M3 model instance."""
    global _embedding_model, _embedding_model_pid

    current_pid = os.getpid()
    if _embedding_model is not None and _embedding_model_pid == current_pid:
        return _embedding_model

    with _model_lock:
        current_pid = os.getpid()
        if _embedding_model is not None and _embedding_model_pid == current_pid:
            return _embedding_model

        if _embedding_model is not None and _embedding_model_pid != current_pid:
            logger.info(
                "Resetting cached embedding model after process change (old_pid=%s, new_pid=%s).",
                _embedding_model_pid,
                current_pid,
            )
            _embedding_model = None
            _embedding_model_pid = None

        t0 = time.perf_counter()
        logger.info("Loading local embedding model %s (offline-only).", EMBEDDING_MODEL_NAME)
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(
                EMBEDDING_MODEL_NAME,
                local_files_only=True,
            )
            actual_dimension = model.get_embedding_dimension()
        except Exception as exc:
            _embedding_model = None
            _embedding_model_pid = None
            logger.exception("Failed to load local embedding model %s.", EMBEDDING_MODEL_NAME)
            raise RuntimeError(
                f"Failed to load local embedding model {EMBEDDING_MODEL_NAME}."
            ) from exc

        if actual_dimension != EMBEDDING_DIMENSION:
            _embedding_model = None
            _embedding_model_pid = None
            raise RuntimeError(
                f"Embedding model {EMBEDDING_MODEL_NAME} returned dimension "
                f"{actual_dimension}; expected {EMBEDDING_DIMENSION}."
            )

        _embedding_model = model
        _embedding_model_pid = current_pid
        logger.info(
            "Loaded embedding model %s (dim=%d) in %.2fs.",
            EMBEDDING_MODEL_NAME,
            actual_dimension,
            time.perf_counter() - t0,
        )
        return _embedding_model
