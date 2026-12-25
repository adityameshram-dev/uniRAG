import os
import json
import faiss

from apps.RAG.embeddings.embedding_model import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL_NAME,
)
from apps.RAG.retrieval.exceptions import EmbeddingModelMismatchError
from apps.RAG.vectorstore.paths import get_vectorstore_path

class FAISSStore():
    def __init__(
        self,
        dimesion=EMBEDDING_DIMENSION,
        store_path=None,
    ):

        if store_path is None:
            store_path = get_vectorstore_path()
        self.store_path = os.fspath(store_path)
        self.index_path = os.path.join(self.store_path, "index.faiss")
        self.manifest_path = os.path.join(self.store_path, "index_manifest.json")
        
        self.dimension = dimesion
        self.index = None

        if self.index_exists():
            self.load_index()
        else:
            self.create_index()
        
        
    def create_index(self):
        self.index = faiss.IndexFlatL2(self.dimension)
        self.save_index()

    def load_index(self):
        self.index = faiss.read_index(self.index_path)
        if self.index.d != self.dimension:
            raise EmbeddingModelMismatchError(
                f"FAISS index dimension {self.index.d} does not match the "
                f"configured embedding dimension {self.dimension}; "
                "re-index documents with the configured embedding model."
            )

    def save_index(self):
        folder_path = os.path.dirname(self.index_path)
        if folder_path and not os.path.exists(folder_path):
            os.makedirs(folder_path, exist_ok=True)
            
        faiss.write_index(self.index, self.index_path)
        self.save_manifest()

    def save_manifest(self):
        manifest = {
            "embedding_model": EMBEDDING_MODEL_NAME,
            "dimension": self.dimension,
            "normalized": False,
        }
        with open(self.manifest_path, "w", encoding="utf-8") as file:
            json.dump(manifest, file, indent=2)

    def validate_identity(self):
        if not os.path.exists(self.manifest_path):
            raise EmbeddingModelMismatchError(
                "The existing FAISS index has no embedding-model manifest, so "
                "its vectors cannot be verified. Run "
                "'python migrate_embeddings.py --rebuild' to re-embed the "
                "stored chunks safely before using this index."
            )

        try:
            with open(self.manifest_path, "r", encoding="utf-8") as file:
                manifest = json.load(file)
        except (OSError, json.JSONDecodeError) as exc:
            raise EmbeddingModelMismatchError(
                "The FAISS embedding-model manifest is missing or invalid; "
                "rebuild the index from its stored chunks."
            ) from exc

        if (
            not isinstance(manifest, dict)
            or manifest.get("embedding_model") != EMBEDDING_MODEL_NAME
            or manifest.get("dimension") != self.dimension
            or manifest.get("normalized") is not False
        ):
            raise EmbeddingModelMismatchError(
                "The FAISS index embedding configuration differs from "
                f"{EMBEDDING_MODEL_NAME} ({self.dimension} dimensions, "
                "unnormalized vectors). Run "
                "'python migrate_embeddings.py --rebuild' to re-index."
            )

    def get_index(self):
        return self.index

    def index_exists(self):
        return os.path.exists(self.index_path)