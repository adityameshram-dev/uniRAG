"""
Initialize an empty BGE-M3 index or explicitly rebuild an existing index.

Usage:
    python migrate_embeddings.py
    python migrate_embeddings.py --rebuild

The rebuild reads existing chunk text from metadata.json, creates a fresh
index using the configured embedding model, and keeps timestamped backups of
the original index and metadata before replacing anything.
"""

import argparse
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import shutil
import tempfile

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "uniRAG.settings")
django.setup()

import faiss
import numpy as np

from apps.RAG.embeddings.embedding_model import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL_NAME,
    get_embedding_model,
)

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

STORE_PATH = Path("apps/RAG/vectorstore_data")
INDEX_PATH = STORE_PATH / "index.faiss"
METADATA_PATH = STORE_PATH / "metadata.json"
MANIFEST_PATH = STORE_PATH / "index_manifest.json"
BATCH_SIZE = 16


def _manifest() -> dict[str, object]:
    return {
        "embedding_model": EMBEDDING_MODEL_NAME,
        "dimension": EMBEDDING_DIMENSION,
        "normalized": False,
    }


def _read_metadata() -> tuple[dict[str, dict], list[str]]:
    if not METADATA_PATH.exists():
        raise ValueError("metadata.json is required to rebuild the index.")

    with METADATA_PATH.open("r", encoding="utf-8") as file:
        metadata = json.load(file)
    if not isinstance(metadata, dict):
        raise ValueError("metadata.json must contain a vector-id mapping.")

    try:
        indexed_records = sorted(
            ((int(vector_id), record) for vector_id, record in metadata.items()),
            key=lambda item: item[0],
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("metadata.json contains an invalid vector id.") from exc

    texts: list[str] = []
    ordered_metadata: dict[str, dict] = {}
    for expected_id, (vector_id, record) in enumerate(indexed_records):
        if vector_id != expected_id or not isinstance(record, dict):
            raise ValueError(
                "Vector metadata must contain one record per contiguous "
                "FAISS vector id before rebuilding."
            )
        text = record.get("chunk_text") or record.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Metadata for vector {vector_id} has no stored chunk text; "
                "the existing index and metadata were left unchanged."
            )
        texts.append(text)
        ordered_metadata[str(vector_id)] = record
    return ordered_metadata, texts


def _rebuild_existing_index() -> None:
    if not INDEX_PATH.exists():
        raise ValueError("Cannot rebuild: index.faiss does not exist.")

    original_index = faiss.read_index(str(INDEX_PATH))
    original_metadata, texts = _read_metadata()
    if original_index.ntotal != len(texts):
        raise ValueError(
            f"FAISS has {original_index.ntotal} vectors but metadata has "
            f"{len(texts)} chunks; the existing files were left unchanged."
        )

    model = get_embedding_model()
    if model.get_embedding_dimension() != EMBEDDING_DIMENSION:
        raise ValueError(
            f"{EMBEDDING_MODEL_NAME} does not produce "
            f"{EMBEDDING_DIMENSION}-dimensional vectors."
        )

    rebuilt = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
    for start in range(0, len(texts), BATCH_SIZE):
        batch = np.asarray(
            model.encode(
                texts[start : start + BATCH_SIZE],
                convert_to_numpy=True,
                normalize_embeddings=False,
            ),
            dtype=np.float32,
        )
        expected_rows = min(BATCH_SIZE, len(texts) - start)
        if batch.shape != (expected_rows, EMBEDDING_DIMENSION):
            raise ValueError(
                f"Embedding batch returned shape {batch.shape}; expected "
                f"({expected_rows}, {EMBEDDING_DIMENSION})."
            )
        if not np.isfinite(batch).all():
            raise ValueError("Embedding model returned non-finite values.")
        rebuilt.add(batch)

    STORE_PATH.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STORE_PATH) as temp_dir:
        temp_index = Path(temp_dir) / "index.faiss"
        temp_manifest = Path(temp_dir) / "index_manifest.json"
        faiss.write_index(rebuilt, str(temp_index))
        temp_manifest.write_text(
            json.dumps(_manifest(), indent=2),
            encoding="utf-8",
        )

        backup_suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
        backups = [
            (INDEX_PATH, STORE_PATH / f"index.faiss.backup-{backup_suffix}"),
            (
                METADATA_PATH,
                STORE_PATH / f"metadata.json.backup-{backup_suffix}",
            ),
        ]
        if MANIFEST_PATH.exists():
            backups.append(
                (
                    MANIFEST_PATH,
                    STORE_PATH / f"index_manifest.json.backup-{backup_suffix}",
                )
            )

        for source, backup in backups:
            shutil.copy2(source, backup)
        os.replace(temp_index, INDEX_PATH)
        os.replace(temp_manifest, MANIFEST_PATH)

    logger.info(
        "Rebuilt %d vectors with %s; original index and metadata backups "
        "were preserved.",
        rebuilt.ntotal,
        EMBEDDING_MODEL_NAME,
    )


def initialize(rebuild: bool = False) -> None:
    STORE_PATH.mkdir(parents=True, exist_ok=True)

    if INDEX_PATH.exists():
        if rebuild:
            _rebuild_existing_index()
            return

        index = faiss.read_index(str(INDEX_PATH))
        if not MANIFEST_PATH.exists():
            raise ValueError(
                "The existing index has no embedding-model manifest and "
                "cannot be verified. No data was changed. Run "
                "'python migrate_embeddings.py --rebuild' to re-embed "
                "stored chunks and create backups."
            )
        with MANIFEST_PATH.open("r", encoding="utf-8") as file:
            manifest = json.load(file)
        if manifest != _manifest() or index.d != EMBEDDING_DIMENSION:
            raise ValueError(
                "The existing index uses a different or unverified embedding "
                "configuration. Run 'python migrate_embeddings.py --rebuild'."
            )
        if not METADATA_PATH.exists():
            raise ValueError(
                "The index metadata is missing. Restore metadata.json or "
                "rebuild only after recovering the original chunk text."
            )
        with METADATA_PATH.open("r", encoding="utf-8") as file:
            metadata = json.load(file)
        if not isinstance(metadata, dict) or len(metadata) != index.ntotal:
            raise ValueError(
                "FAISS vector count and metadata records do not match; "
                "the existing files were left unchanged."
            )
        logger.info(
            "Existing verified index preserved: dimension=%d, vectors=%d",
            index.d,
            index.ntotal,
        )
        return

    if METADATA_PATH.exists():
        with METADATA_PATH.open("r", encoding="utf-8") as file:
            old_metadata = json.load(file)
        if old_metadata:
            raise ValueError(
                "metadata.json exists without index.faiss. Restore the "
                "matching index or reconcile these files before initializing."
            )

    empty_index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
    faiss.write_index(empty_index, str(INDEX_PATH))
    MANIFEST_PATH.write_text(
        json.dumps(_manifest(), indent=2),
        encoding="utf-8",
    )
    if not METADATA_PATH.exists():
        METADATA_PATH.write_text("{}", encoding="utf-8")
    logger.info(
        "Initialized an empty %s index (%d dimensions).",
        EMBEDDING_MODEL_NAME,
        EMBEDDING_DIMENSION,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Re-embed stored chunks and preserve backups of the current index and metadata.",
    )
    arguments = parser.parse_args()
    try:
        initialize(rebuild=arguments.rebuild)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc
