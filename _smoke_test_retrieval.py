"""
Temporary smoke test for the retrieval pipeline.

Verifies that all retrieval modules import cleanly and the core flow works
end-to-end WITHOUT requiring a live Ollama server, a DB connection, or the
slow sentence-transformers model load.

Run from project root:
    .venv\\Scripts\\python.exe _smoke_test_retrieval.py
"""
import os
import sys

sys.path.insert(0, os.getcwd())

print("=== Retrieval pipeline smoke test ===\n")

failures = []

# 1. Import every module
modules = [
    "apps.RAG.retrieval.exceptions",
    "apps.RAG.retrieval.loader",
    "apps.RAG.retrieval.search",
    "apps.RAG.retrieval.metadata_retriever",
    "apps.RAG.retrieval.filters",
    "apps.RAG.retrieval.reranker",
    "apps.RAG.retrieval.context_builder",
    "apps.RAG.retrieval.prompt.prompt_builder",
    "apps.RAG.retrieval.llm.ollama_client",
    "apps.RAG.retrieval.query_embedder",
    "apps.RAG.retrieval.services.rag_service",
]
for mod in modules:
    try:
        __import__(mod)
        print(f"[OK] import {mod}")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{mod}: {exc}")
        print(f"[FAIL] import {mod}: {exc}")

# 2. Loader: read the real index + metadata
print("\n--- Loader ---")
from apps.RAG.retrieval.loader import get_index_loader  # noqa: E402

try:
    loader = get_index_loader()
    idx = loader.get_index()
    meta = loader.get_metadata()
    print(f"[OK] index ntotal={idx.ntotal} dim={loader.dimension}")
    print(f"[OK] metadata records={len(meta)}")
except Exception as exc:  # noqa: BLE001
    failures.append(f"loader: {exc}")
    print(f"[FAIL] loader: {exc}")

# 3. Filters
print("\n--- Filters ---")
from apps.RAG.retrieval.filters import apply_filters  # noqa: E402

sample_records = [
    {"text": "a", "file_name": "r1.pdf", "document_type": "pdf", "user_id": 1},
    {"text": "b", "file_name": "r2.pdf", "document_type": "pdf", "user_id": 2},
]
filtered = apply_filters(sample_records, {"user_id": 1})
print(f"[OK] user filter -> {len(filtered)} record(s)")
filtered = apply_filters(sample_records, {"file_type": "pdf"})
print(f"[OK] file_type filter -> {len(filtered)} record(s)")
filtered = apply_filters(sample_records, None)
print(f"[OK] no filter -> {len(filtered)} record(s)")

# 4. Context builder
print("\n--- Context Builder ---")
from apps.RAG.retrieval.context_builder import ContextBuilder  # noqa: E402

cb = ContextBuilder(max_chars=1000)
ctx = cb.build(sample_records)
print(f"[OK] context built ({len(ctx)} chars):")
print(ctx[:200])

# 5. Prompt builder
print("\n--- Prompt Builder ---")
from apps.RAG.retrieval.prompt.prompt_builder import PromptBuilder  # noqa: E402

pb = PromptBuilder()
prompt = pb.build("What is X?", ctx)
print(f"[OK] prompt built ({len(prompt)} chars)")
print(prompt[:200])

# 6. Reranker
print("\n--- Reranker ---")
from apps.RAG.retrieval.reranker import RerankerPipeline, noop_reranker  # noqa: E402

rr = RerankerPipeline(noop_reranker)
out = rr.rerank(sample_records, "q")
print(f"[OK] reranker pass-through -> {len(out)} records")

# 7. Ollama client (offline test - should raise typed error)
print("\n--- Ollama Client (offline) ---")
from apps.RAG.retrieval.llm.ollama_client import OllamaClient  # noqa: E402
from apps.RAG.retrieval.exceptions import (  # noqa: E402
    LLMConnectionError,
    LLMTimeoutError,
)

client = OllamaClient(base_url="http://127.0.0.1:1", timeout=2)  # unreachable port
try:
    client.generate("test")
    failures.append("ollama: expected connection error but got success")
    print("[FAIL] expected connection error, got success")
except LLMConnectionError:
    print("[OK] ollama offline -> LLMConnectionError raised (expected)")
except LLMTimeoutError:
    # On Windows an unreachable port can surface as a TimeoutError instead of
    # a socket connection refused; the client correctly maps it to a typed
    # RetrievalError either way.
    print("[OK] ollama offline -> LLMTimeoutError raised (typed RetrievalError)")
except Exception as exc:  # noqa: BLE001
    failures.append(f"ollama: unexpected {type(exc).__name__}: {exc}")
    print(f"[WARN] ollama raised {type(exc).__name__}: {exc}")

# 8. RagService end-to-end (without LLM or a slow embedding model).
print("\n--- RAGService (with fake LLM + fake embedder) ---")
from apps.RAG.retrieval.services.rag_service import RAGService, RAGConfig  # noqa: E402
import apps.RAG.retrieval.services.rag_service as rag_service  # noqa: E402

import numpy as np  # noqa: E402


def fake_embed(query: str) -> np.ndarray:
    # A zero vector of the right dimension is fine for an end-to-end flow check.
    return np.zeros((384,), dtype=np.float32)


# Patch the symbol inside rag_service's own namespace (it was imported there
# via ``from apps.RAG.retrieval.query_embedder import generate_query_embedding``).
rag_service.generate_query_embedding = fake_embed  # type: ignore[assignment]


class FakeOllama:
    def generate(self, prompt):
        return "Fake answer."


service = RAGService(ollama_client=FakeOllama())  # type: ignore[arg-type]
try:
    result = service.answer("test query", RAGConfig(top_k=5, include_timings=True))
    print(f"[OK] answer keys: {sorted(result.keys())}")
    print(f"[OK] answer={result['answer']!r}")
    print(f"[OK] sources={len(result['sources'])} chunks={len(result['retrieved_chunks'])}")
    print(f"[OK] timings={result.get('timings')}")
except Exception as exc:  # noqa: BLE001
    failures.append(f"rag_service: {exc}")
    print(f"[FAIL] rag_service: {exc}")

print("\n=== Smoke test complete ===")
if failures:
    print(f"\nFAILURES ({len(failures)}):")
    for f in failures:
        print(" -", f)
    sys.exit(1)
else:
    print("\nALL CHECKS PASSED")

