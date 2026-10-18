from sentence_transformers import SentenceTransformer

_embedding_model = None

# BGE-M3 produces 1024-dimensional multilingual embeddings that support
# cross-language retrieval (English, Hindi, Marathi, and 100+ languages).
EMBEDDING_MODEL_NAME = "BAAI/bge-m3"
EMBEDDING_DIMENSION = 1024


def get_embedding_model():
    global _embedding_model

    if _embedding_model is None:
        _embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    return _embedding_model