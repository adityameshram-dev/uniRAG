import numpy as np

from .embedding_model import get_embedding_model
from .embedding_model import EMBEDDING_DIMENSION


def generate_embeddings(chunks):
    if not chunks:
        return np.empty((0, EMBEDDING_DIMENSION), dtype=np.float32)

    model = get_embedding_model()

    embeddings = model.encode(
        chunks,
        convert_to_numpy=True,
        normalize_embeddings=False,
    )

    embeddings = np.asarray(embeddings, dtype=np.float32)
    if embeddings.ndim != 2 or embeddings.shape != (len(chunks), EMBEDDING_DIMENSION):
        raise ValueError(
            f"Expected {len(chunks)} embeddings with dimension "
            f"{EMBEDDING_DIMENSION}; got shape {embeddings.shape}."
        )
    if not np.isfinite(embeddings).all():
        raise ValueError("Embedding model returned non-finite values.")

    return embeddings