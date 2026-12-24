# UniRAG Performance Bottlenecks

**Test date:** 2026-12-24
**Evidence:** Local bounded performance probe

## P0 / High

### B-001 - BGE-M3 cold-load memory spike

**Evidence**

- Baseline RSS: 408.86 MB
- Cold embedding completion RSS: 1,908.43 MB
- Delta: approximately 1,499.57 MB

**Impact**

The embedding model can consume roughly 1.9 GB RSS after loading. Low-memory desktop machines may become unstable during the first document upload or query.

**Optimization**

1. Load the model lazily only when indexing/retrieval is first needed.
2. Pre-load it before the server is considered ready and report memory state.
3. Do not create separate model instances per request.
4. Consider CPU-only or quantized alternatives only after recall benchmarks.

**Required verification**

- Measure model load on the packaged desktop executable.
- Repeat cold start and warm request in an isolated process.
- Set memory budget in CI or a local release checklist.

### B-002 - PDF text and page extraction is repeated

**Evidence**

- For a small 11-page PDF:
  - `extract()` took 11.482 seconds
  - `extract_pages()` took 21.856 seconds
- Both results were for the same file.

**Impact**

The upload pipeline may spend 33 seconds or more extracting the same PDF twice before chunking and embedding.

**Optimization**

1. Use one PDF extraction path that returns plain text plus page text.
2. Cache the result within `process_done()` for both metadata/chunking.
3. Avoid re-opening the PDF for every `count_pages()` call.
4. Add per-step timings to the upload response/log.

**Required verification**

- Benchmark one real digital PDF.
- Confirm text and page extraction use one disk/open call set.
- Assert no second full extraction occurs in the processing log.

## P1 / Medium

### B-003 - Django/Python startup is slow

**Evidence**

- `manage.py check`: 20.185 seconds.

**Impact**

Desktop launch and development server startup include a large ML dependency/import stack.

**Optimization**

1. Separate lightweight Django startup from deferred heavy models.
2. Lazy-load EasyOCR/BLIP/Whisper only for relevant file types.
3. Keep BGE-M3 lazy or prewarm after the server is ready.
4. Profile import-time modules.

**Required verification**

- Measure desktop server ready time instead of only Django check.
- Compare startup with and without `easyocr`, Whisper, and BGE-M3 imports.

### B-004 - Warm embedding latency is stable but model-dependent

**Evidence**

- Cold 8 chunks: 2.730 seconds
- Warm 8 chunks: 0.330 seconds
- Repeated warm runs: 0.1435-0.153 sec for 4 chunks

**Impact**

Embedding remains a visible per-document cost, even after model load.

**Optimization**

1. Batch chunks across a document instead of encoding individually.
2. Reuse cached embeddings for identical chunks where safe.
3. Persist a stable model identity and avoid accidental re-index.

**Required verification**

- Batch 100, 500, and 1,000 chunks.
- Compare throughput and memory.
- Ensure cache keys do not mix documents/users.

### B-005 - `count_pages()` is called twice

**Evidence**

Metadata generation calls `count_pages(file_path)` for both `pages` and `total_pages`, reopening a PDF twice.

**Impact**

Extra local file I/O and PDF parsing increase processing time for large PDFs.

**Optimization**

Compute `page_count` once and reuse it for both fields.

### B-006 - Ollama answer latency depends on model and context

**Evidence**

- Small 2-token live prompts: 400.9-482.9 ms.

**Impact**

Representative full answers may be slower due to longer context and generated tokens.

**Optimization**

1. Keep context bounded.
2. Avoid follow-up rewrite plus full answer if the query is clearly standalone.
3. Configure a meaningful timeout and preserve fallback behavior.

**Required verification**

- Test 128/512/1024 context character bounds.
- Test 64/256/512 predicted tokens.
- Record p50/p95 across at least 20 prompts.

## P2 / Low or Unconfirmed

### B-007 - Scanned PDF handling

**Evidence**

A 7.931 MB PDF produced 5.963 seconds of processing and only 14 extracted characters.

**Impact**

The pipeline may treat an image-only PDF as processed while producing almost no usable text.

**Optimization**

1. Detect extraction text below a page/document threshold.
2. Add OCR fallback.
3. Return a per-file “no text/OCR needed” status instead of completed.

**Required verification**

- Use one known scanned PDF.
- Assert OCR text, page count, and `extracted=true` only after successful extraction.

### B-008 - Memory leak status is unconfirmed

**Evidence**

Five warm embedding runs grew RSS only 3.11 MB after warmup.

**Impact**

This is a reassuring short run, but it does not demonstrate safe behavior over hours or repeated document uploads.

**Optimization**

Run a 30-minute or 100-document soak and track RSS after model warmup.

### B-009 - FAISS disk and rebuild cost is unmeasured

**Evidence**

In-memory synthetic add/search was 1.1/2.7 ms.

**Impact**

Disk metadata write, index write, loader reload, and rebuild can dominate larger operations.

**Optimization**

1. Measure disk writes separately.
2. Batch vector insertions.
3. Avoid full index rebuild for a single document removal.

## 17. Recommended Next Measurements

1. A real single-document browser upload with extraction timings.
2. 10-document batch processing.
3. 100/1,000/10,000 vector FAISS disk benchmark.
4. OCR image/PDF benchmark.
5. BGE-M3 batch throughput 100/500/1,000 chunks.
6. Full RAG answer P95 for one short and one long context.
7. 30-minute repeated upload/query RSS soak.
8. Desktop packaged executable cold/warm startup.
