
import os

# Prevent Hugging Face network requests.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from sentence_transformers import SentenceTransformer

_embedding_model = None

# BGE-M3 supports multilingual embeddings.
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIMENSION = 1024


def get_embedding_model():
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(
            EMBEDDING_MODEL_NAME,
            local_files_only=True
        )

        actual_dimension = _embedding_model.get_embedding_dimension()
        if actual_dimension != EMBEDDING_DIMENSION:
            _embedding_model = None
            raise RuntimeError(
                f"Embedding model {EMBEDDING_MODEL_NAME} returned dimension "
                f"{actual_dimension}; expected {EMBEDDING_DIMENSION}."
            )

    return _embedding_model
