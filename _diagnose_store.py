"""
Temporary diagnostic script - verifies FAISS index / metadata consistency.

This is NOT part of the retrieval pipeline. It exists only to investigate
why metadata.json is empty while index.faiss contains vectors.

Run from project root:
    .venv\\Scripts\\python.exe _diagnose_store.py
"""
import json
import os
import sys

# Ensure project root is importable when run from anywhere
sys.path.insert(0, os.getcwd())

print("=== VectorStore Diagnosis ===\n")

from apps.RAG.vectorstore.faiss_store import FAISSStore  # noqa: E402

store = FAISSStore()
index = store.get_index()

print(f"index.ntotal      : {index.ntotal}")
print(f"index.dimension   : {store.dimension}")
print(f"index file exists : {store.index_exists()}")

metadata_path = "apps/RAG/vectorstore_data/metadata.json"
exists = os.path.exists(metadata_path)
size = os.path.getsize(metadata_path) if exists else None
print(f"metadata exists   : {exists}")
print(f"metadata size     : {size} bytes")

# Simulate exactly what VectorIndexer.add_embeddings does via _load_all_metadata
print("\n--- Reproducing _load_all_metadata() ---")
try:
    with open(metadata_path, "r", encoding="utf-8") as file:
        raw = json.load(file)
    print(f"json.load OK -> {type(raw).__name__} with {len(raw)} records")
    items = list(raw.items())[:2]
    for key, value in items:
        print(f"  sample id={key}: {value}")
except json.JSONDecodeError as exc:
    print(f"json.load raised JSONDecodeError: {exc}")
except FileNotFoundError:
    print("json.load raised FileNotFoundError")

print("\n--- Calling VectorIndexer._load_all_metadata() ---")
try:
    from apps.RAG.vectorstore.index import VectorIndexer  # noqa: E402

    vi = VectorIndexer()
    loaded = vi._load_all_metadata()
    print(f"result -> {type(loaded).__name__} with {len(loaded)} records")
except Exception as exc:  # noqa: BLE001
    print(f"VectorIndexer._load_all_metadata() raised {type(exc).__name__}: {exc}")

print("\n=== Diagnosis complete ===")

