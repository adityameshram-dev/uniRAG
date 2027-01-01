"""Initialize or safely rebuild UniRAG's configured FAISS embedding index.

Usage:
    python migrate_embeddings.py
    python migrate_embeddings.py --rebuild

A rebuild re-embeds the stored chunk text using the configured model. It leaves
metadata unchanged and preserves timestamped backups before replacing the FAISS
index or embedding manifest.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "uniRAG.settings")

import django

django.setup()

import faiss
import numpy as np

from apps.RAG.embeddings.embedding_model import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL_NAME,
    get_embedding_model,
)
from apps.RAG.vectorstore.locking import fsync_path, vectorstore_lock
from apps.RAG.vectorstore.paths import get_vectorstore_path

logger = logging.getLogger(__name__)
BATCH_SIZE = 16


def _store_paths() -> tuple[Path, Path, Path, Path]:
    store_path = get_vectorstore_path()
    return (
        store_path,
        store_path / "index.faiss",
        store_path / "metadata.json",
        store_path / "index_manifest.json",
    )


def _manifest() -> dict[str, object]:
    return {
        "embedding_model": EMBEDDING_MODEL_NAME,
        "dimension": EMBEDDING_DIMENSION,
        "normalized": False,
    }


def _read_metadata(metadata_path: Path) -> tuple[dict[str, Any], list[str]]:
    if not metadata_path.exists():
        raise ValueError("metadata.json is required to rebuild the index.")

    try:
        with metadata_path.open("r", encoding="utf-8") as file:
            metadata = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError("metadata.json is not valid JSON.") from exc

    if not isinstance(metadata, dict):
        raise ValueError("metadata.json must contain a vector-id mapping.")

    try:
        indexed_records = sorted(
            ((int(vector_id), record) for vector_id, record in metadata.items()),
            key=lambda item: item[0],
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("metadata.json contains an invalid vector id.") from exc

    expected_ids = {str(vector_id) for vector_id in range(len(indexed_records))}
    if set(metadata) != expected_ids:
        raise ValueError(
            "metadata.json must use canonical vector IDs ('0' through "
            "'ntotal-1') before rebuilding."
        )

    texts: list[str] = []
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

    return metadata, texts


def _embed_chunks(texts: list[str]) -> faiss.Index:
    model = get_embedding_model()
    if model.get_embedding_dimension() != EMBEDDING_DIMENSION:
        raise ValueError(
            f"{EMBEDDING_MODEL_NAME} does not produce "
            f"{EMBEDDING_DIMENSION}-dimensional vectors."
        )

    rebuilt = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
    for start in range(0, len(texts), BATCH_SIZE):
        batch_texts = texts[start : start + BATCH_SIZE]
        batch = np.asarray(
            model.encode(
                batch_texts,
                convert_to_numpy=True,
                normalize_embeddings=False,
            ),
            dtype=np.float32,
        )
        expected_shape = (len(batch_texts), EMBEDDING_DIMENSION)
        if batch.shape != expected_shape:
            raise ValueError(
                f"Embedding batch returned shape {batch.shape}; expected "
                f"{expected_shape}."
            )
        if not np.isfinite(batch).all():
            raise ValueError("Embedding model returned non-finite values.")
        rebuilt.add(batch)

    return rebuilt


def _write_manifest_temp(path: Path, manifest: dict[str, object]) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
        file.flush()
        os.fsync(file.fileno())


def _backup_existing_files(
    store_path: Path,
    index_path: Path,
    metadata_path: Path,
    manifest_path: Path,
) -> dict[Path, Path]:
    suffix = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    sources = [index_path, metadata_path]
    if manifest_path.exists():
        sources.append(manifest_path)

    backups: dict[Path, Path] = {}
    for source in sources:
        backup = store_path / f"{source.name}.backup-{suffix}"
        shutil.copy2(source, backup)
        fsync_path(backup)
        backups[source] = backup
    return backups


def _rebuild_existing_index() -> None:
    store_path, index_path, metadata_path, manifest_path = _store_paths()
    with vectorstore_lock(store_path):
        if not index_path.exists():
            raise ValueError("Cannot rebuild: index.faiss does not exist.")

        original_index = faiss.read_index(str(index_path))
        _original_metadata, texts = _read_metadata(metadata_path)
        if original_index.ntotal != len(texts):
            raise ValueError(
                f"FAISS has {original_index.ntotal} vectors but metadata has "
                f"{len(texts)} chunks; the existing files were left unchanged."
            )

        # Complete all parsing and embedding before touching existing files.
        rebuilt = _embed_chunks(texts)
        store_path.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=store_path) as temp_dir:
            temp_path = Path(temp_dir)
            staged_index = temp_path / "index.faiss"
            staged_manifest = temp_path / "index_manifest.json"
            rollback_index = temp_path / "index.faiss.rollback"
            faiss.write_index(rebuilt, str(staged_index))
            fsync_path(staged_index)
            _write_manifest_temp(staged_manifest, _manifest())

            backups = _backup_existing_files(
                store_path,
                index_path,
                metadata_path,
                manifest_path,
            )
            try:
                os.replace(staged_index, index_path)
                os.replace(staged_manifest, manifest_path)
            except OSError:
                backup_index = backups[index_path]
                try:
                    shutil.copy2(backup_index, rollback_index)
                    fsync_path(rollback_index)
                    os.replace(rollback_index, index_path)
                except OSError:
                    logger.critical(
                        "Failed to restore the previous FAISS index after "
                        "migration persistence failed; backup retained at %s",
                        backup_index,
                        exc_info=True,
                    )
                raise

        logger.info(
            "Rebuilt %d vectors with %s; timestamped backups were preserved.",
            rebuilt.ntotal,
            EMBEDDING_MODEL_NAME,
        )


def initialize(rebuild: bool = False) -> None:
    """Validate the configured store, initialize it if empty, or rebuild it."""
    store_path, index_path, metadata_path, manifest_path = _store_paths()
    if rebuild:
        _rebuild_existing_index()
        return

    with vectorstore_lock(store_path):
        store_path.mkdir(parents=True, exist_ok=True)
        if index_path.exists():
            index = faiss.read_index(str(index_path))
            if not manifest_path.exists():
                raise ValueError(
                    "The existing index has no embedding-model manifest and "
                    "cannot be verified. No data was changed. Run "
                    "'python migrate_embeddings.py --rebuild' to re-embed "
                    "stored chunks and create backups."
                )
            try:
                with manifest_path.open("r", encoding="utf-8") as file:
                    manifest = json.load(file)
            except json.JSONDecodeError as exc:
                raise ValueError("The embedding manifest is not valid JSON.") from exc
            if manifest != _manifest() or index.d != EMBEDDING_DIMENSION:
                raise ValueError(
                    "The existing index uses a different or unverified "
                    "embedding configuration. Run "
                    "'python migrate_embeddings.py --rebuild'."
                )
            if not metadata_path.exists():
                raise ValueError(
                    "The index metadata is missing. Restore metadata.json or "
                    "rebuild only after recovering the original chunk text."
                )
            try:
                with metadata_path.open("r", encoding="utf-8") as file:
                    metadata = json.load(file)
            except json.JSONDecodeError as exc:
                raise ValueError("metadata.json is not valid JSON.") from exc
            expected_metadata_ids = {
                str(vector_id) for vector_id in range(index.ntotal)
            }
            if (
                not isinstance(metadata, dict)
                or set(metadata) != expected_metadata_ids
                or any(not isinstance(record, dict) for record in metadata.values())
            ):
                raise ValueError(
                    "FAISS vector IDs and metadata records do not match; "
                    "the existing files were left unchanged."
                )
            logger.info(
                "Existing verified index preserved: dimension=%d, vectors=%d",
                index.d,
                index.ntotal,
            )
            return

        if metadata_path.exists():
            try:
                with metadata_path.open("r", encoding="utf-8") as file:
                    old_metadata = json.load(file)
            except json.JSONDecodeError as exc:
                raise ValueError("metadata.json is not valid JSON.") from exc
            if not isinstance(old_metadata, dict) or old_metadata:
                raise ValueError(
                    "metadata.json exists without index.faiss. Restore the "
                    "matching index or reconcile these files before initializing."
                )

        with tempfile.TemporaryDirectory(dir=store_path) as temp_dir:
            temp_path = Path(temp_dir)
            staged_index = temp_path / "index.faiss"
            staged_manifest = temp_path / "index_manifest.json"
            staged_metadata = temp_path / "metadata.json"
            empty_index = faiss.IndexFlatL2(EMBEDDING_DIMENSION)
            faiss.write_index(empty_index, str(staged_index))
            fsync_path(staged_index)
            _write_manifest_temp(staged_manifest, _manifest())
            metadata_existed = metadata_path.exists()
            if not metadata_existed:
                _write_manifest_temp(staged_metadata, {})

            try:
                if manifest_path.exists():
                    backup_manifest = temp_path / "index_manifest.rollback"
                    shutil.copy2(manifest_path, backup_manifest)
                    fsync_path(backup_manifest)
                else:
                    backup_manifest = None
                os.replace(staged_index, index_path)
                os.replace(staged_manifest, manifest_path)
                if not metadata_existed:
                    os.replace(staged_metadata, metadata_path)
            except OSError:
                # This is initialization of a new store, so only files created
                # by this attempt may be removed. Existing metadata/manifests
                # are deliberately preserved or restored.
                if backup_manifest is not None:
                    try:
                        os.replace(backup_manifest, manifest_path)
                    except OSError:
                        logger.critical(
                            "Failed to restore prior embedding manifest %s",
                            manifest_path,
                            exc_info=True,
                        )
                created_paths = [index_path]
                if not metadata_existed:
                    created_paths.append(metadata_path)
                if backup_manifest is None:
                    created_paths.append(manifest_path)
                for created_path in created_paths:
                    try:
                        created_path.unlink(missing_ok=True)
                    except OSError:
                        logger.critical(
                            "Failed to roll back partial vectorstore initialization: %s",
                            created_path,
                            exc_info=True,
                        )
                raise

        logger.info(
            "Initialized an empty %s index (%d dimensions).",
            EMBEDDING_MODEL_NAME,
            EMBEDDING_DIMENSION,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Re-embed stored chunks and preserve backups of the current index and metadata.",
    )
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        initialize(rebuild=arguments.rebuild)
    except (OSError, ValueError) as exc:
        logger.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
