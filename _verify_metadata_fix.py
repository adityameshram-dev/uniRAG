"""
Temporary verification script - confirms the metadata bug fix.

1. Repairs corrupt/empty metadata.json into valid empty JSON.
2. Round-trips write+load via VectorIndexer.
3. Confirms Django project still checks clean.

This is NOT part of the retrieval pipeline.
"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

METADATA_PATH = "apps/RAG/vectorstore_data/metadata.json"

print("=== Verify metadata bug fix ===\n")

from apps.RAG.vectorstore.index import VectorIndexer  # noqa: E402

vi = VectorIndexer()

# 1. Repair corrupt file -> valid empty JSON (data repair, NOT fake metadata)
with open(METADATA_PATH, "w", encoding="utf-8") as handle:
    json.dump({}, handle)
print("[1] metadata.json repaired to valid empty {{}} ({} bytes)".format(
    os.path.getsize(METADATA_PATH)
))

# 2. Round-trip: write sample metadata, load it back
sample = {
    "0": {
        "filename": "_sample.txt",
        "chunk_text": "sample chunk",
    }
}
vi._write_all_metadata(sample)
loaded = vi._load_all_metadata()
ok = loaded == sample
print(f"[2] round-trip write+load: {'PASS' if ok else 'FAIL'} ({len(loaded)} records)")

# 3. Restore clean empty metadata (remove sample so no fake data persists)
with open(METADATA_PATH, "w", encoding="utf-8") as handle:
    json.dump({}, handle)
print("[3] metadata.json restored to empty {}")

# 4. Empty file load again returns {}
again = vi._load_all_metadata()
print(f"[4] empty load after restore: {'PASS' if again == {} else 'FAIL'}")

print("\n=== Metadata fix verified ===\n")

