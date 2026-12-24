# UniRAG Performance Report

**Test date:** 2026-12-24
**Environment:** Local Windows 11 workstation
**CPU:** Intel 12th Gen Core i5-12450H, 8 cores / 12 logical processors
**Python:** 3.13.5
**Django:** 5.2.17
**BGE-M3:** local SentenceTransformer model
**FAISS:** 1.15.1 CPU
**Ollama:** localhost; `qwen3:1.7b` and `gemma2:2b` installed
**Database:** SQLite desktop mode
**Load:** Small, single-process, bounded measurements only

## 1. Executive Summary

No load test or stress test was run. Measurements are local cold/warm observations on existing test data. They are not production capacity figures.

**Measured observations**

| Area | Measurement |
|---|---:|
| Django `manage.py check` process | 20.185 seconds |
| Login page HTTP | 406 ms first; 60-93 ms warm |
| Small PDF extraction | 11.482 seconds |
| Same small PDF, separate page extraction | 21.856 seconds |
| 7.931 MB PDF extraction | 5.963 seconds; extracted 14 characters |
| BGE-M3 cold 8-chunk embedding | 2.730 seconds |
| BGE-M3 warm 8-chunk embedding | 0.330 seconds |
| BGE-M3 repeated 4-chunk warm runs | 0.1435-0.1528 seconds after warmup |
| Synthetic 1,000-vector FAISS index | 1.1 ms |
| Synthetic top-5 FAISS search | 2.7 ms |
| Ollama 2-token live response | 400.9-482.9 ms |
| Baseline Python process RSS | 402.37 MB |
| BGE-M3 cold process RSS | 1,908.43 MB; +1,499.57 MB |
| Django server RSS | 406.39 MB |

**Preliminary conclusions**

- PDF processing performs expensive extraction twice in the `process_done` path.
- BGE-M3 cold model loading dominates embedding startup cost and can raise RSS by approximately 1.5 GB.
- Warm embedding generation is much faster and appears stable over five repeated runs.
- Synthetic FAISS indexing/search is fast relative to extraction and model loading.
- The 7.931 MB PDF yielded only 14 extracted characters, which likely indicates an image/scanned or extraction-sensitive document rather than an extraction timing problem.
- Live Ollama generation was fast for a 2-token response, but it is only a latency probe, not a representative answer benchmark.

## 2. Django Application Startup

### Test

Ran:

```powershell
Measure-Command { python manage.py check }
```

### Result

- 20.185 seconds, including Python, Django, ML-library imports, and system checks.

The Django development server was also started and later responded within 406 ms on the first HTTP request and 60-93 ms on warm requests. The first HTTP value is not a server cold-start measurement because the server was already listening before the curl timing.

## 3. Dashboard Loading

The login page is not the authenticated dashboard, because no browser login session was used for this HTTP probe.

Five repeated HTTP requests to `/`:

| Request | HTTP Code | Time to Start | Total |
|---|---:|---:|---:|
| 1 | 200 | 405.780 ms | 406.226 ms |
| 2 | 200 | 78.616 ms | 92.827 ms |
| 3 | 200 | 60.424 ms | 74.781 ms |
| 4 | 200 | 65.840 ms | 66.293 ms |
| 5 | 200 | 60.260 ms | 73.498 ms |

Warm HTTP median/typical total is approximately 73-93 ms.

## 4. PDF Upload Processing

No destructive or high-volume upload test was performed. Existing media files were used read-only, and no application source or existing user file was modified.

Upload processing code combines:

1. File save
2. Duplicate/session state
3. `extract(file_path)`
4. `extract_pages(file_path)`
5. Cleaning/chunking
6. Embedding
7. FAISS and metadata writes

The browser previously confirmed that a valid PDF appeared in the upload feed, but browser upload-to-extraction completion was not measured in this performance run.

## 5. PDF Text Extraction

### Small real PDF

File:

`Artificial_Intelligence_bb29af16.pdf`

- Size: 174,683 bytes / 0.167 MB
- Extracted text: 12,572 characters
- 11 pages
- Text extraction: 11.482 seconds
- Separate page-aware extraction: 21.856 seconds

The two extraction calls are separate and potentially repeated work; `process_done()` calls both `extract()` and `extract_pages()` for PDFs.

### Large existing PDF

File:

`1791441044056_Circular_Selected_Institute_(1)_bae5cd66.pdf`

- Size: 7.931 MB
- Text extraction: 5.963 seconds
- Extracted characters: 14

Only 14 characters indicates the fixture is likely image/scanned or extraction-sensitive. It should not be used as a text throughput benchmark.

## 6. OCR Processing

OCR was not executed.

Not measured:

- EasyOCR image OCR
- BLIP image captioning
- OCR fallback for scanned PDFs
- Large image memory cost

The machine has a local model path for BLIP, but live OCR was excluded to avoid unnecessary model initialization and to keep the test bounded.

## 7. Embedding Generation

### Cold/warm 8 chunks

| State | Time | RSS Before | RSS After | RSS Delta |
|---|---:|---:|---:|---:|
| Cold | 2.730 sec | 408.86 MB | 1,908.43 MB | +1,499.57 MB |
| Warm | 0.330 sec | 1,908.43 MB | 1,906.45 MB | -1.98 MB |

### Repeated warm runs

Four chunks per run:

| Run | Time |
|---|---:|
| 1 | 3.410 sec |
| 2 | 0.150 sec |
| 3 | 0.146 sec |
| 4 | 0.144 sec |
| 5 | 0.153 sec |

RSS samples:

`1903.35, 1906.44, 1906.45, 1906.45, 1906.46 MB`

Growth after warmup: 3.11 MB across five runs. This is a small warm-run RSS observation, not proof of no leak over hours or production scale.

## 8. FAISS Indexing

Synthetic bounded test:

- 1,000 vectors
- 1,024 dimensions
- 32-bit float
- `IndexFlatL2`

| Operation | Time |
|---|---:|
| Add 1,000 vectors | 1.1 ms |
| Top-5 search | 2.7 ms |

The synthetic in-memory index does not measure disk write, metadata JSON write, rebuild, concurrent writes, or an existing 100K+ vector index.

## 9. Retrieval Response

The synthetic FAISS top-5 search completed in 2.7 ms.

The full retrieval response includes additional work:

- Memory history lookup
- Optional Ollama query rewrite
- Memory embedding/retrieval
- Query embedding
- FAISS search
- Metadata lookup/filter/rerank
- Context assembly
- Ollama answer generation

Live full retrieval was not measured because it would require an indexed test document and an Ollama answer call.

## 10. Ollama Response

One live small prompt was sent to `qwen3:1.7b`:

```text
Reply with exactly: OK
num_predict: 2
```

Three sequential wall times:

- 482.9 ms
- 423.8 ms
- 400.9 ms

The endpoint was reachable and returned successfully. These values are for a very short constrained response and are not representative of normal 512-token answers.

## 11. Memory Consumption

| State | RSS |
|---|---:|
| Plain interpreter plus PyTorch/FAISS/SentenceTransformer imports | 402.37 MB |
| BGE-M3 after cold model load | 1,908.43 MB |
| Django server process | 406.39 MB |

The cold BGE-M3 load is a memory spike of approximately 1.5 GB. A desktop process that holds this model in memory may remain near 1.9 GB RSS.

No hourly soak test was run. Memory-leak status is unconfirmed beyond five warm embedding runs.

## 12. CPU Usage

System:

- 8 cores / 12 logical processors

No dedicated CPU monitor was sustained during all operations. The Django server process accumulated 40.92 CPU seconds during the observed run and used 55 threads.

No sustained CPU utilization percentage or per-function CPU profile was captured.

## 13. Large PDF Handling

Large fixture:

- 7.931 MB
- Extraction completed in 5.963 seconds
- Resulted in 14 characters

This was not a valid text throughput test. It should be classified as image/scanned extraction-sensitive until OCR is validated.

## 14. Multiple Document Processing

Multiple-document processing was not executed in a load-like manner. The browser run used one PDF only.

No:

- Concurrent uploads
- Batch processing benchmark
- 10-document aggregate timing
- 100-document aggregate timing

was performed.

## 15. Repeated Computation Risks

Confirmed:

1. PDF text and PDF pages are extracted by two separate paths for PDFs.
2. BGE-M3 model initialization is avoided after first load by module-global caching.
3. Ollama query rewrite and answer generation are separate model calls for follow-up questions.
4. Memory retrieval and conversation history are checked before document retrieval.

Potential:

1. Page text is extracted again for cleaning and chunking after extraction, depending on the pipeline path.
2. Metadata calls `count_pages()` twice for a PDF.
3. FAISS loader and metadata reload behavior can add disk reads after writes.

## 16. Test Data and Safety

Safe fixtures:

- Existing repository PDF media
- In-memory synthetic FAISS vectors
- A two-token Ollama prompt
- Local HTTP requests

No:

- 10x or 100x load
- Real user accounts
- Existing uploads deleted
- Production endpoint testing
- Large image/OCR battery
- Continuous memory soak

was performed.
