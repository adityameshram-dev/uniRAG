"""
Migration script: Re-embed all existing document chunks with BGE-M3 (1024-dim)
and rebuild the FAISS index.

Usage:
    python migrate_embeddings.py

This script:
1. Backs up the old index.faiss and metadata.json
2. Loads the new BGE-M3 model
3. Re-embeds every chunk from metadata.json using the new model
4. Creates a new 1024-dim FAISS index
5. Writes the updated index and metadata

Safe to run multiple times — skips if index is already 1024-dim.
"""

import json
import os
import shutil
import logging

import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "uniRAG.settings")
django.setup()

import faiss
import numpy as np

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

STORE_PATH = "apps/RAG/vectorstore_data"
INDEX_PATH = os.path.join(STORE_PATH, "index.faiss")
METADATA_PATH = os.path.join(STORE_PATH, "metadata.json")

BACKUP_INDEX = os.path.join(STORE_PATH, "index.faiss.bak384")
BACKUP_METADATA = os.path.join(STORE_PATH, "metadata.json.bak384")


def migrate():
    # --- Pre-checks ---
    if not os.path.exists(INDEX_PATH):
        logger.info("No existing FAISS index found. Nothing to migrate.")
        return

    old_index = faiss.read_index(INDEX_PATH)
    old_dim = old_index.d
    old_ntotal = old_index.ntotal

    logger.info("Existing index: dimension=%d, ntotal=%d", old_dim, old_ntotal)

    if old_dim == 1024:
        logger.info("Index is already 1024-dim. Skipping migration.")
        return

    if old_ntotal == 0:
        logger.info("Index is empty. Creating fresh 1024-dim index.")
        new_index = faiss.IndexFlatL2(1024)
        faiss.write_index(new_index, INDEX_PATH)
        logger.info("Done — empty 1024-dim index created.")
        return

    # --- Load metadata ---
    if not os.path.exists(METADATA_PATH):
        logger.error("metadata.json not found. Cannot migrate without chunk texts.")
        return

    with open(METADATA_PATH, "r", encoding="utf-8") as f:
        all_metadata = json.load(f)

    if not isinstance(all_metadata, dict):
        logger.error("metadata.json root is not a dict.")
        return

    # --- Backup ---
    logger.info("Backing up old index and metadata...")
    shutil.copy2(INDEX_PATH, BACKUP_INDEX)
    shutil.copy2(METADATA_PATH, BACKUP_METADATA)
    logger.info("Backups saved: %s, %s", BACKUP_INDEX, BACKUP_METADATA)

    # --- Load the new embedding model ---
    logger.info("Loading BGE-M3 embedding model (this may take a minute on first run)...")
    from apps.RAG.embeddings.embedding_model import get_embedding_model
    model = get_embedding_model()

    # --- Collect chunks in order ---
    # Sort by integer vector ID to maintain deterministic ordering
    sorted_ids = sorted(all_metadata.keys(), key=lambda x: int(x))

    chunk_texts = []
    valid_ids = []
    for vid in sorted_ids:
        record = all_metadata[vid]
        if not isinstance(record, dict):
            continue
        text = record.get("chunk_text") or ""
        if not text.strip():
            logger.warning("Vector %s has no chunk_text; will embed empty string.", vid)
        chunk_texts.append(text)
        valid_ids.append(vid)

    if not chunk_texts:
        logger.error("No chunk texts found in metadata. Cannot re-embed.")
        return

    logger.info("Re-embedding %d chunks with BGE-M3...", len(chunk_texts))

    # Batch encode (sentence-transformers handles batching internally)
    embeddings = model.encode(
        chunk_texts,
        convert_to_numpy=True,
        show_progress_bar=True,
        batch_size=32,
    )

    embeddings = np.asarray(embeddings, dtype=np.float32)
    logger.info("Embeddings shape: %s", embeddings.shape)

    if embeddings.shape[1] != 1024:
        logger.error(
            "Unexpected embedding dimension: %d (expected 1024).",
            embeddings.shape[1],
        )
        return

    # --- Build new FAISS index ---
    new_index = faiss.IndexFlatL2(1024)
    new_index.add(embeddings)
    logger.info("New FAISS index built: ntotal=%d, dim=%d", new_index.ntotal, new_index.d)

    # --- Remap metadata to new sequential IDs ---
    new_metadata = {}
    for new_id, old_id in enumerate(valid_ids):
        new_metadata[str(new_id)] = all_metadata[old_id]

    # --- Write to disk ---
    faiss.write_index(new_index, INDEX_PATH)
    with open(METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(new_metadata, f, indent=4, ensure_ascii=False)

    logger.info("Migration complete!")
    logger.info("  Old: dim=%d, ntotal=%d", old_dim, old_ntotal)
    logger.info("  New: dim=%d, ntotal=%d", new_index.d, new_index.ntotal)
    logger.info("  Metadata entries: %d", len(new_metadata))

    # --- Invalidate loader cache ---
    try:
        from apps.RAG.retrieval.loader import IndexLoader
        if IndexLoader._instance is not None:
            IndexLoader._instance.reload()
            logger.info("IndexLoader cache invalidated.")
    except Exception as exc:
        logger.warning("Could not invalidate IndexLoader cache: %s", exc)


if __name__ == "__main__":
    migrate()
