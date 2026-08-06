# UniRAG — Universal Retrieval-Augmented Generation System

[![Django](https://img.shields.io/badge/Django-6.0-green)](https://www.djangoproject.com/)
[![Python](https://img.shields.io/badge/Python-3.10+-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

UniRAG is an **offline, self-hosted RAG platform** built with Django. Upload
PDFs, Word documents, images, and audio files; UniRAG extracts their text,
chunks it, embeds it, stores it in a local FAISS vector index, and lets you
ask questions that are answered from your documents using a local LLM — all
fully offline.

---

## Table of Contents

- [Features](#features)
- [Project Overview](#project-overview)
- [Architecture](#architecture)
- [Folder Structure](#folder-structure)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [How Indexing Works](#how-indexing-works)
- [How Retrieval Works](#how-retrieval-works)
- [The Vector Database (FAISS)](#the-vector-database-faiss)
- [Embeddings](#embeddings)
- [LLM Integration (Ollama)](#llm-integration-ollama)
- [API Routes](#api-routes)
- [Screenshots](#screenshots)
- [Troubleshooting](#troubleshooting)
- [Future Improvements](#future-improvements)
- [License](#license)

---

## Features

- **Multi-format upload** — PDF, DOCX, PNG, JPG, JPEG, WEBP, WAV, MP3, M4A, WEBM.
- **Automatic extraction** — PyMuPDF (PDF), python-docx (Word), EasyOCR
  (images), Whisper (audio).
- **Text cleaning** — per-format cleaning for PDFs, DOCX, OCR, and audio.
- **Smart chunking** — recursive character splitting with per-format
  chunk size / overlap.
- **Local embeddings** — `BAAI/bge-small-en-v1.5` via sentence-transformers
  (fully offline).
- **FAISS vector store** — flat L2 index persisted to disk, auto-refreshing
  so **every uploaded document** is searchable.
- **Multi-document retrieval** — top-K search across the entire index; the
  context builder combines chunks from **all relevant files**.
- **Local LLM** — Ollama integration (`/api/generate`) for offline answers.
- **Clean RAG pipeline** — search → metadata → filter → re-rank (optional) →
  context → prompt → answer.

---

## Project Overview

UniRAG is a **final-year diploma project** demonstrating a complete offline
RAG system. The upload + extraction + indexing layers are fully implemented,
and the retrieval + generation pipeline is wired end-to-end through the chat
interface.

### Data Flow

```
Upload
  ↓
Extraction        (apps/documents/extractor.py)
  ↓
Cleaning          (apps/RAG/preprocessing/cleaner/clean.py)
  ↓
Chunking          (apps/RAG/chunking/chunk.py)
  ↓
Embedding         (apps/RAG/embeddings/generator.py)
  ↓
FAISS + Metadata  (apps/RAG/vectorstore/index.py → index.faiss + metadata.json)
  ↓
Query Embedding   (apps/RAG/retrieval/query_embedder.py)
  ↓
Similarity Search (apps/RAG/retrieval/search.py)
  ↓
Metadata Retrieve (apps/RAG/retrieval/metadata_retriever.py)
  ↓
Filter + Rerank   (apps/RAG/retrieval/filters.py, reranker.py)
  ↓
Build Context     (apps/RAG/retrieval/context_builder.py)
  ↓
Build Prompt      (apps/RAG/retrieval/prompt/prompt_builder.py)
  ↓
LLM               (apps/RAG/retrieval/llm/ollama_client.py)
  ↓
Answer
```

---

## Architecture

The project follows Django's multi-app layout with a clear separation of
concerns:

| Layer | Module | Responsibility |
|-------|--------|----------------|
| **Accounts** | `apps/accounts` | Login, signup, logout, password reset |
| **Workspace** | `apps/workspace` | Dashboard, upload orchestration, chat API |
| **Documents** | `apps/documents` | Format detection + text extraction |
| **RAG** | `apps/RAG` | Chunking, cleaning, embeddings, vector store, retrieval |
| **Chat (legacy)** | `apps/chat` | Older dummy chat route (not used by the UI) |

### Key Design Decisions

- **Indexing** (`VectorIndexer`) appends new vectors to the FAISS index and
  writes metadata **once** per batch, avoiding a full-file rewrite per chunk.
- **Retrieval** (`IndexLoader`) is a **self-healing singleton**: it caches
  the index + metadata for performance, but detects on-disk changes
  (via `ntotal`) and reloads automatically. This is the fix for the
  multi-document retrieval bug — newly uploaded documents are always
  searchable.
- **One embedding model** is reused for both documents and queries
  (`get_embedding_model`), ensuring compatible vector spaces.
- **Typed exceptions** (`apps/RAG/retrieval/exceptions.py`) let the chat view
  respond gracefully to empty indexes, offline LLMs, dimension mismatches,
  and corrupt metadata.

---

## Folder Structure

```
uniRAG/
├── .gitignore              # Git ignore rules
├── .venv/                  # Local virtual environment
├── _diagnose_store.py      # Diagnostic helper script
├── _smoke_test_retrieval.py # Retrieval smoke-test script
├── _verify_metadata_fix.py # Metadata fix verification script
├── apps/                   # Django applications
│   ├── accounts/           # Authentication and user account UI
│   │   ├── admin.py        # Admin registrations
│   │   ├── apps.py         # App configuration
│   │   ├── models.py       # Account-related models
│   │   ├── tests.py        # App tests
│   │   ├── urls.py         # Auth routes
│   │   ├── views.py        # Login/signup/reset views
│   │   ├── __init__.py
│   │   ├── migrations/     # Database migrations
│   │   └── templatetags/   # Template helper tags
│   │       ├── __init__.py
│   │       └── user_icon.py
│   ├── chat/               # Legacy chat app
│   │   ├── apps.py
│   │   ├── services.py     # Chat-related service helpers
│   │   ├── urls.py
│   │   ├── views.py        # Legacy chat views
│   │   └── __init__.py
│   ├── documents/          # Document ingestion and extraction
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── extractor.py   # Main extraction orchestrator
│   │   ├── models.py       # Document metadata models
│   │   ├── __init__.py
│   │   ├── extractors/     # Format-specific extractors
│   │   │   ├── audio_extractor.py
│   │   │   ├── detector.py
│   │   │   ├── docx_extractor.py
│   │   │   ├── image_extractor.py
│   │   │   ├── pdf_extractor.py
│   │   │   └── __init__.py
│   │   └── migrations/     # Document app migrations
│   ├── RAG/                # Core RAG pipeline
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py       # RAG-related models
│   │   ├── pipeline.py     # Document processing orchestration
│   │   ├── tests.py
│   │   ├── views.py        # RAG views and endpoints
│   │   ├── __init__.py
│   │   ├── chunking/       # Chunking utilities
│   │   │   ├── chunk.py
│   │   │   └── chunk_config.py
│   │   ├── embeddings/     # Embedding models and generators
│   │   │   ├── embedding_model.py
│   │   │   └── generator.py
│   │   ├── preprocessing/  # Cleaning and metadata preparation
│   │   │   ├── cleaner/    # Format-specific text cleaners
│   │   │   │   ├── audio.py
│   │   │   │   ├── clean.py
│   │   │   │   ├── common.py
│   │   │   │   ├── docx.py
│   │   │   │   ├── image.py
│   │   │   │   ├── pdf.py
│   │   │   │   └── __init__.py
│   │   │   ├── language.py
│   │   │   └── metadata.py
│   │   ├── retrieval/      # Search, filtering, ranking, and prompting
│   │   │   ├── context_builder.py
│   │   │   ├── exceptions.py
│   │   │   ├── filters.py
│   │   │   ├── loader.py
│   │   │   ├── metadata_retriever.py
│   │   │   ├── query_embedder.py
│   │   │   ├── rag_service.py
│   │   │   ├── reranker.py
│   │   │   ├── search.py
│   │   │   ├── llm/        # LLM integration helpers
│   │   │   │   ├── ollama_client.py
│   │   │   │   └── __init__.py
│   │   │   ├── prompt/     # Prompt construction logic
│   │   │   │   ├── prompt_builder.py
│   │   │   │   └── __init__.py
│   │   │   └── __init__.py
│   │   ├── vectorstore/    # FAISS index storage logic
│   │   │   ├── faiss_store.py
│   │   │   └── index.py
│   │   ├── vectorstore_data/ # Persisted FAISS index and metadata
│   │   │   ├── index.faiss
│   │   │   └── metadata.json
│   │   └── migrations/     # RAG app migrations
│   └── workspace/          # Dashboard, upload flow, and UI views
│       ├── admin.py
│       ├── apps.py
│       ├── exceptions.py
│       ├── models.py
│       ├── tests.py
│       ├── urls.py
│       ├── views.py
│       ├── __init__.py
│       ├── migrations/     # Workspace app migrations
│       └── services/       # Upload and orchestration helpers
│           ├── upload_service.py
│           └── __init__.py
├── media/                  # Uploaded media files
│   └── uploads/            # User-uploaded documents and assets
├── static/                 # Front-end assets
│   ├── CSS/                # Stylesheets
│   │   ├── about.css
│   │   ├── auth.css
│   │   ├── common.css
│   │   ├── dataprivacy.css
│   │   ├── forgot.css
│   │   ├── help.css
│   │   ├── history.css
│   │   ├── index.css
│   │   ├── myprofile.css
│   │   └── settings.css
│   ├── Images/             # Static images
│   │   ├── cross.png
│   │   ├── favicon.ico
│   │   ├── GitHub.png
│   │   ├── Google.png
│   │   ├── LinkedIn.png
│   │   └── logo/           # Logo images
│   │       ├── logo2.png
│   │       ├── logo5.png
│   │       ├── logo7.png
│   │       └── logo8.png
│   └── JS/                 # JavaScript files
│       ├── about.js
│       ├── auth.js
│       ├── dataprivacy.js
│       ├── forgot.js
│       ├── help.js
│       ├── history.js
│       ├── index.js
│       ├── myprofile.js
│       └── settings.js
├── templetes/              # Django HTML templates
│   ├── accounts/           # Authentication templates
│   │   ├── auth.html
│   │   └── forgot.html
│   └── workspace/          # Dashboard and app templates
│       ├── about.html
│       ├── dataprivacy.html
│       ├── help.html
│       ├── history.html
│       ├── index.html
│       ├── myprofile.html
│       └── settings.html
├── uniRAG/                 # Project package configuration
│   ├── asgi.py             # ASGI entrypoint
│   ├── settings.py         # Django settings
│   ├── urls.py             # Project URL routing
│   ├── wsgi.py             # WSGI entrypoint
│   └── __init__.py
├── database.sql            # MySQL database schema script
├── manage.py               # Django management entrypoint
├── requirements.txt        # Python package dependencies
├── README.md               # Project documentation
└── .gitignore              # Git ignore rules
```

---

## Installation

### Prerequisites

- Python **3.10+**
- MySQL (or edit `settings.py` to use SQLite)
- [Ollama](https://ollama.com/) with a pulled model (e.g. `qwen3:1.7b`) for
  the LLM step
- ~500 MB disk for the embedding model + extraction libraries

### Steps

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/uniRAG.git
cd uniRAG

# 2. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create the database
mysql -u root -p < database.sql

# 5. Configure DB credentials in uniRAG/settings.py
#    DATABASES = {
#        'default': {
#            'ENGINE': 'django.db.backends.mysql',
#            'NAME': 'uniRAG_DB',
#            'USER': 'root',
#            'PASSWORD': 'your_password',
#            'HOST': 'localhost',
#            'PORT': '3306',
#        }
#    }

# 6. Run migrations and collect static files
python manage.py migrate
python manage.py collectstatic

# 7. Start the server
python manage.py runserver
```

Visit `http://127.0.0.1:8000`.

---

## Configuration

### Environment / Settings

Most settings live in `uniRAG/settings.py`. Key values:

| Setting | Location | Purpose |
|---------|----------|---------|
| `DATABASES` | `settings.py` | MySQL connection |
| `MEDIA_ROOT` | `settings.py` | Where uploaded files are stored |
| `STATICFILES_DIRS` | `settings.py` | Static asset location |
| Embedding model | `apps/RAG/embeddings/embedding_model.py` | `BAAI/bge-small-en-v1.5` |
| Chunk sizes | `apps/RAG/chunking/chunk_config.py` | Per-format `chunk_size` / `chunk_overlap` |
| LLM model | `RAGConfig.model` / `ollama_client.py` | Ollama model tag (default `qwen3:1.7b`) |
| Ollama URL | `RAGConfig.ollama_base_url` | `http://localhost:11434` |

### Embedding Model Location

The embedding model is loaded with `local_files_only=True`. Ensure
`BAAI/bge-small-en-v1.5` is downloaded into the Hugging Face cache:

```bash
# First run downloads it automatically (needs internet once),
# or pre-download it:
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5')"
```

---

## Usage

1. **Sign up / log in** at `/`.
2. Go to the **workspace** (`/workspace/`).
3. **Upload files** — PDF, DOCX, image, or audio.
4. Click **Done** to extract text from all pending files. UniRAG cleans,
   chunks, embeds, and indexes each document into FAISS.
5. **Ask questions** in the chat box. The system searches the **entire**
   vector index (all documents), builds a context from the most relevant
   chunks across files, and answers via the local LLM. Sources are shown.

---

## How Indexing Works

1. **Extraction** — the file extension selects the right extractor
   (`apps/documents/extractors/detector.py`).
2. **Cleaning** — `clean_text()` removes control chars, normalises unicode,
   collapses spaces/newlines, and applies format-specific rules.
3. **Chunking** — `createchunks()` uses `RecursiveCharacterTextSplitter`
   with per-format `chunk_size` / `chunk_overlap`.
4. **Embedding** — `generate_embeddings()` encodes all chunks with the shared
   sentence-transformer model.
5. **Indexing** — `VectorIndexer.add_embeddings()` appends vectors to FAISS
   (starting at `index.ntotal`) and merges metadata into `metadata.json` in a
   **single write**. The FAISS index and metadata are persisted to
   `apps/RAG/vectorstore_data/`.
6. **Cache invalidation** — after indexing, the retrieval loader cache is
   invalidated so the next query sees the newly added document.

---

## How Retrieval Works

1. **Query embedding** — the query is embedded with the **same** model used
   for documents.
2. **Similarity search** — FAISS `IndexFlatL2.search()` returns the top-K
   nearest vectors across the **entire** index (all documents).
3. **Metadata retrieval** — FAISS vector ids are mapped back to their
   metadata records (filename, page, chunk text, user, etc.).
4. **Filtering (optional)** — records can be filtered by `user_id`,
   `document`, or `file_type`.
5. **Re-ranking (optional)** — a pluggable pass-through re-ranker is
   provided (subclass to add a real cross-encoder / BM25 re-ranker).
6. **Context builder** — merges chunks into a bounded context string. It
   deduplicates **within** a file but **never across files**, and caps each
   file's contribution so multiple documents appear in the context.
7. **Prompt builder** — wraps the context + question in a structured prompt.
8. **LLM** — Ollama generates the final answer from the provided context.

Because the loader is **self-healing**, every uploaded document is included
in the FAISS search — fixing the earlier bug where only the first document
was used.

---

## The Vector Database (FAISS)

- **Store**: `apps/RAG/vectorstore_data/`
  - `index.faiss` — the FAISS index (flat L2, 384-dim).
  - `metadata.json` — a dict keyed by vector id → record metadata.
- **Indexer**: `apps/RAG/vectorstore/index.py`
  - `VectorIndexer.add_embeddings()` appends vectors and merges metadata.
  - `invalidate_index_loader()` keeps retrieval in sync after indexing.
- **Loader**: `apps/RAG/retrieval/loader.py`
  - `IndexLoader` is a cached singleton that **self-heals** when the on-disk
    index changes (compares `ntotal`).
- **Search**: `apps/RAG/retrieval/search.py`
  - `SimilaritySearcher` validates dimensions and handles empty indexes.

---

## Embeddings

- **Model**: `BAAI/bge-small-en-v1.5` (384-dim), loaded once and reused.
- **Library**: sentence-transformers.
- **Offline**: `local_files_only=True`; first run downloads the model.
- **Usage**: the same model is used for both document chunks and queries to
  keep the vector spaces comparable.

---

## LLM Integration (Ollama)

UniRAG talks to a local Ollama server over HTTP:

- **Endpoint**: `POST /api/generate`
- **Base URL**: `http://localhost:11434`
- **Model**: `qwen3:1.7b` (any installed tag works)
- **Timeout**: configurable (default 120s)
- **Errors**: mapped to typed exceptions (`LLMConnectionError`,
  `LLMTimeoutError`, `LLMResponseError`).

Install Ollama and pull a model:

```bash
ollama pull qwen3:1.7b
```

---

## API Routes

| Method | URL | What it does |
|--------|-----|--------------|
| GET/POST | `/` | Login / signup |
| GET | `/workspace/` | Main dashboard |
| POST | `/workspace/upload/` | Upload a file (multipart) |
| POST | `/workspace/remove/` | Remove an uploaded file |
| POST | `/workspace/done/` | Extract + index all pending files |
| POST | `/workspace/chat/` | Ask a RAG question (form: `question`, `top_k`) |
| GET | `/logout/` | Logout |
| GET/POST | `/forgot-password/` | Password reset |
| POST | `/api/chat/` | Legacy dummy chat (not used by the UI) |

**Chat response shape** (`/workspace/chat/`):

```json
{
  "success": true,
  "answer": "The answer text...",
  "sources": [{"file_name": "...", "page": 3, "chunk_id": 12}],
  "retrieved_chunks": [ ... ],
  "timings": {"embedding": 0.1, "search": 0.01, "llm": 2.4}
}
```

---

## Screenshots

> Screenshots of the login page, upload dashboard, and chat interface will be
> added here.

| Login | Upload | Chat |
|-------|--------|------|
| paste your screenshot | paste your screenshot | paste your screenshot |

---

## Troubleshooting

| Problem | Likely cause | Fix |
|---------|--------------|-----|
| `IndexNotFoundError` | No documents indexed yet | Upload + click "Done" first |
| `LLMConnectionError` | Ollama not running | Start Ollama (`ollama serve`) |
| `LLMTimeoutError` | Model too slow / large | Increase `ollama_timeout` or use a smaller model |
| `DimensionMismatchError` | Embedding model changed | Rebuild the index with the same model |
| Empty / unhelpful answers | No relevant chunks retrieved | Ensure documents were indexed; increase `top_k` |
| Only one document answered | (old bug) | Pull latest code — loader now self-heals |
| `metadata.json` corrupt | Interrupted write / old bug | Delete `index.faiss` + `metadata.json` and re-upload |

### Rebuilding the Vector Store

If the index/metadata ever become inconsistent, delete both files and
re-upload your documents:

```bash
rm apps/RAG/vectorstore_data/index.faiss
rm apps/RAG/vectorstore_data/metadata.json
```

---

## Future Improvements

- Persist documents and metadata in the Django DB (instead of session only).
- Add a real re-ranker (cross-encoder / BM25 fusion).
- Support per-user index namespaces (currently filtered by `user_id`).
- Add streaming LLM responses for a snappier chat.
- Add unit tests for the retrieval pipeline.
- Add a hybrid retriever (dense + sparse) for better recall.
- Dockerise the app + Ollama for one-command setup.

---

## License

MIT
