import os
import json
import logging
import numpy as np

from .faiss_store import FAISSStore
from .paths import get_vectorstore_path
from apps.RAG.retrieval.exceptions import MetadataNotFoundError

logger = logging.getLogger(__name__)


def invalidate_index_loader() -> None:
    """Drop the retrieval loader cache so the next query sees new vectors.

    Called after indexing so the shared ``IndexLoader`` singleton reloads
    from disk on the next retrieval. This is the key fix for the
    multi-document retrieval bug: without it, a newly uploaded document
    would be invisible to chat even though it is on disk.
    """
    try:
        from apps.RAG.retrieval.loader import IndexLoader

        if IndexLoader._instance is not None:
            IndexLoader._instance.reload()
            logger.info("IndexLoader cache invalidated after indexing.")
    except Exception as exc:  # noqa: BLE001 - invalidation is best-effort
        logger.warning(
            "Could not invalidate IndexLoader cache (%s). %s",
            type(exc).__name__,
            exc,
        )


class VectorIndexer:

    def __init__(self):
        self.store = FAISSStore()
        self.index = self.store.get_index()
        self.store.validate_identity()

        self.metadata_path = get_vectorstore_path("metadata.json")

    def add_embedding(self, embedding, metadata):
        """
        Add a single embedding vector (or a batch of them) to the index.

        If a 2D array (batch) is passed, each row is added as its own vector.
        """
        embedding = np.asarray(embedding, dtype="float32")

        if embedding.ndim == 1:
            embedding = embedding.reshape(1, -1)

        self._validate_dimension(embedding)
        all_metadata = self._load_all_metadata()
        self._validate_metadata_count(all_metadata)

        start_id = self.index.ntotal
        self.index.add(embedding)
        self.store.save_index()

        # Save metadata once for all added vectors (one row == one vector)
        for i in range(embedding.shape[0]):
            all_metadata[str(start_id + i)] = metadata
        self._write_all_metadata(all_metadata)

        # Ensure the retrieval loader picks up the newly added vectors.
        invalidate_index_loader()

    def save_metadata(self, vector_id, metadata):
        all_metadata = self._load_all_metadata()
        all_metadata[str(vector_id)] = metadata
        self._write_all_metadata(all_metadata)

    def _validate_dimension(self, embeddings):
        """Ensure embedding dimension matches the FAISS index dimension."""
        if embeddings.ndim == 1:
            dim = embeddings.shape[0]
        else:
            dim = embeddings.shape[1]

        if dim != self.store.dimension:
            raise ValueError(
                f"Embedding dimension {dim} does not match index dimension "
                f"{self.store.dimension}."
            )
        if not np.isfinite(embeddings).all():
            raise ValueError("Embeddings contain non-finite values.")

    def _load_all_metadata(self) -> dict:
        """Load metadata dict (keyed by str vector id) from disk.

        A missing metadata file is valid only for an empty index. Corrupt or
        incomplete metadata must not be replaced with a partial mapping.
        """
        if not os.path.exists(self.metadata_path):
            if self.index.ntotal == 0:
                return {}
            raise MetadataNotFoundError(
                "Metadata is missing for a non-empty FAISS index; refusing "
                "to add vectors without preserving existing mappings."
            )

        try:
            with open(self.metadata_path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except (json.JSONDecodeError, OSError) as exc:
            raise MetadataNotFoundError(
                f"Could not read existing vector metadata: {exc}"
            ) from exc

        if not isinstance(data, dict):
            raise MetadataNotFoundError(
                "Metadata root must be a dict keyed by vector id."
            )

        return data

    def _validate_metadata_count(self, all_metadata: dict) -> None:
        if len(all_metadata) != self.index.ntotal:
            raise MetadataNotFoundError(
                f"FAISS contains {self.index.ntotal} vectors but metadata "
                f"contains {len(all_metadata)} records; refusing to add "
                "vectors to an inconsistent index."
            )

    def _write_all_metadata(self, all_metadata):
        folder_path = os.path.dirname(self.metadata_path)

        if folder_path and not os.path.exists(folder_path):
            os.makedirs(folder_path, exist_ok=True)

        with open(self.metadata_path, "w", encoding="utf-8") as file:
            json.dump(all_metadata, file, indent=4, ensure_ascii=False)

    def add_embeddings(self, embeddings: np.ndarray, metadata_list: list):
        """
        Add multiple embeddings and their metadata.

        metadata.json is written only ONCE after all vectors are inserted,
        avoiding a full-file rewrite for every single chunk.
        """

        # Convert to float32 (required by FAISS); asarray avoids a copy
        # when the array is already float32.
        embeddings = np.asarray(embeddings, dtype=np.float32)

        if embeddings.ndim != 2 or embeddings.shape[0] != len(metadata_list):
            raise ValueError(
                "Embedding rows and metadata records must have matching counts."
            )
        self._validate_dimension(embeddings)
        all_metadata = self._load_all_metadata()
        self._validate_metadata_count(all_metadata)

        # Get starting vector ID
        start_id = self.index.ntotal

        # Add all embeddings at once
        self.index.add(embeddings)

        # Save updated FAISS index
        self.store.save_index()

        # Load existing metadata once, merge all new records, write once
        for i, metadata in enumerate(metadata_list):
            all_metadata[str(start_id + i)] = metadata
        self._write_all_metadata(all_metadata)

        # Ensure the retrieval loader picks up the newly added vectors.
        invalidate_index_loader()

        return list(range(start_id, start_id + len(metadata_list)))

    def get_total_vectors(self):
        return self.index.ntotal
