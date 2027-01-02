# UniRAG

UniRAG is a self-hosted, offline document intelligence system built with Django and local AI tooling. It enables users to upload documents, extract and clean their text, index them in a vector database, and ask natural-language questions about the content using a retrieval-augmented generation (RAG) pipeline.

The system is designed to work fully on a local machine without requiring cloud APIs, making it suitable for privacy-sensitive environments, research workflows, and personal document search.

## Overview

UniRAG combines several key components:

- Document ingestion for PDF, DOCX, image, and audio files
- Text extraction and preprocessing
- Chunking and embedding generation
- Semantic search with FAISS
- Context assembly and prompt construction
- Local LLM response generation through Ollama

This project is intended to demonstrate a complete offline RAG workflow from file upload to answer generation.

## Features

- Multi-format document upload support
- PDF, DOCX, image, and audio extraction
- Automatic text cleaning and normalization
- Recursive chunking for better retrieval coverage
- Local embeddings using SentenceTransformers
- FAISS-based vector indexing and search
- Retrieval across all indexed documents
- Context-aware answer generation using local models
- Django-based web interface for user interaction
- Optional table analysis for extracted structured data

### Optional table analysis

Enable **Analysis Mode** in the chat input to run supported table questions
against complete, chat-scoped extracted table data. UniRAG detects columns
dynamically, performs calculations with Pandas, and uses the local Ollama model
only to explain the computed results. With the mode off, the existing chat/RAG
behavior is retained.

## Tech Stack

- Python 3.10+
- Django
- FAISS
- SentenceTransformers
- PyMuPDF, python-docx, EasyOCR, Whisper
- Ollama
- MySQL / SQLite-compatible Django setup

## Architecture

The project follows a modular application structure, separating responsibilities across the Django apps:

- `apps/accounts` – authentication and user account management
- `apps/workspace` – dashboard, upload flow, and chat interface
- `apps/documents` – extraction and file-type handling
- `apps/RAG` – cleaning, chunking, embedding, vector search, and retrieval logic

### Core data flow

```text
Upload document
  ↓
Detect file type
  ↓
Extract raw text
  ↓
Clean and normalize text
  ↓
Split into chunks
  ↓
Generate embeddings
  ↓
Store vectors in FAISS
  ↓
Embed user query
  ↓
Search relevant chunks
  ↓
Build context
  ↓
Generate answer with Ollama
```

## Project Structure

```text
uniRAG/
├── apps/
│   ├── accounts/
│   ├── documents/
│   ├── RAG/
│   └── workspace/
├── media/
│   └── uploads/
├── static/
│   ├── CSS/
│   ├── Images/
│   └── JS/
├── templetes/
│   ├── accounts/
│   └── workspace/
├── uniRAG/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── database.sql
├── manage.py
├── requirements.txt
├── README.md
├── create_test_user.py
├── _id_check.py
└── .gitignore
```

## Prerequisites

Before running the project, ensure the following are installed:

- Python 3.10 or higher
- Django-compatible environment
- MySQL or SQLite configuration support
- Ollama installed and running locally
- A local model pulled in Ollama, such as `qwen3:1.7b`

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/yourusername/uniRAG.git
cd uniRAG
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

On Windows:

```bash
.venv\Scripts\activate
```

On Linux/macOS:

```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables and database

Copy `.env.example` to `.env` and fill in your local values (never commit `.env`):

```bash
cp .env.example .env
```

In PowerShell:

```powershell
Copy-Item .env.example .env
```

Generate a fresh Django secret key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Key security and database environment variables:

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django cryptographic signing key (required when `DJANGO_DEBUG=false` in non-desktop mode) |
| `DJANGO_DEBUG` | `true` for local development, `false` for production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames (defaults to `127.0.0.1,localhost`) |
| `UNIRAG_DESKTOP` | `1` for desktop SQLite + `%LOCALAPPDATA%\UniRAG` mode, `0` for MySQL mode |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | MySQL connection settings (used when `UNIRAG_DESKTOP=0`) |
| `UNIRAG_BLIP_MODEL_PATH` | Local BLIP image-captioning model directory; image captioning stays offline and reports a clear error if the directory/files are unavailable |
| `UNIRAG_MAX_UPLOAD_SIZE_MB` | Maximum document upload size in MB (default: `25`; validated server-side with content-signature checks) |
| `UNIRAG_MAX_PROFILE_IMAGE_SIZE_MB` | Maximum profile photo upload size in MB (default: `5`; `.png`/`.jpg`/`.jpeg`/`.webp` magic-byte validated) |
| `UNIRAG_MAX_CHAT_QUESTION_LENGTH` | Maximum chat question length in characters (default: `4000`; `top_k` must be an integer between `1` and `20`) |
| `UNIRAG_AUTH_RATE_LIMIT_ENABLED` | Enable/disable local cache-backed rate limiting on login and password reset (default: `true`) |
| `UNIRAG_LOGIN_RATE_LIMIT_MAX_ATTEMPTS` / `UNIRAG_LOGIN_RATE_LIMIT_WINDOW_SECONDS` | Failed login attempt limit and window in seconds (defaults: `5` / `300`) |
| `UNIRAG_PASSWORD_RESET_RATE_LIMIT_MAX_ATTEMPTS` / `UNIRAG_PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS` | Password reset request limit and window in seconds (defaults: `5` / `300`) |

Supported upload formats are `.pdf`, `.docx`, `.png`, `.jpg`, `.jpeg`, `.webp`,
`.wav`, `.mp3`, `.m4a`, and `.webm` (`.txt` is not supported). Uploads are
validated against empty files, maximum size (including during streaming disk
writes), and actual file content signatures/ZIP structure. Password-protected
and permission-restricted PDFs return safe, document-specific error messages
without exposing PyMuPDF exceptions or internal paths, while remaining files in
the batch continue processing.

For image captioning, place the BLIP processor and model files in a local
directory (the default is `models/blip-image-captioning-base`) or set
`UNIRAG_BLIP_MODEL_PATH` in `.env` to that directory. Model weights are not
bundled with the source checkout; no network download is attempted at runtime.

In desktop mode (`UNIRAG_DESKTOP=1`), UniRAG stores SQLite data, uploaded files,
logs, FAISS vector files, long-term memory (`long_term_memory.json`), and a
locally generated secret key under `%LOCALAPPDATA%\UniRAG`.

#### Secret Rotation

If this repository was previously cloned or shared while older commits contained
a hardcoded Django `SECRET_KEY` or MySQL password:

1. Generate a new `DJANGO_SECRET_KEY` and set it in your local `.env` (existing
   Django sessions signed with the old key will be invalidated).
2. In desktop mode, deleting `%LOCALAPPDATA%\UniRAG\secret_key` forces a new
   key to be generated on next launch.
3. Change the MySQL password on your database server (`ALTER USER ... IDENTIFIED BY '...'`)
   and update `DB_PASSWORD` in `.env`.
4. Never commit real passwords, SMTP app passwords, tokens, or `.env` files.

### 5. Apply database migrations

```bash
python manage.py migrate
```

### 6. Collect static files

```bash
python manage.py collectstatic
```

### 7. Start the development server

```bash
python manage.py runserver
```

The application will be available at:

```text
http://127.0.0.1:8000
```

## Ollama Setup

This project uses Ollama for local LLM inference.

Install Ollama and pull a model:

```bash
ollama pull qwen3:1.7b
```

Make sure the Ollama service is running locally on:

```text
http://localhost:11434
```

### RAG generation settings

The RAG service reads these optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `UNIRAG_OLLAMA_MODEL` | `qwen3:1.7b` | Local Ollama model |
| `UNIRAG_OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama API address |
| `UNIRAG_OLLAMA_TIMEOUT` | `180` | Maximum socket-idle timeout for answer generation, in seconds |
| `UNIRAG_OLLAMA_REWRITE_TIMEOUT` | `15` | Follow-up query rewrite timeout, in seconds |
| `UNIRAG_OLLAMA_THINK` | `false` | Ollama `think` API field; use `auto` to omit it |
| `UNIRAG_OLLAMA_TEMPERATURE` | `0.2` | Answer-generation temperature |
| `UNIRAG_OLLAMA_TOP_P` | `0.8` | Nucleus sampling threshold |
| `UNIRAG_OLLAMA_REPEAT_PENALTY` | `1.15` | Penalty for repeated tokens |
| `UNIRAG_OLLAMA_NUM_PREDICT` | `180` | Maximum generated answer tokens |
| `UNIRAG_OLLAMA_NUM_CTX` | `4096` | Ollama context window |

Response language is selected from the original question, with an explicit
language instruction taking priority over memory and rewritten retrieval
queries. Repeated, incomplete, or clearly mixed-language generations receive
one stricter retry; if that remains invalid, the service returns a separate
safe generation-failure message. The exact no-result message remains reserved
for questions that cannot be answered from the uploaded documents.

For example, in PowerShell:

```powershell
$env:UNIRAG_OLLAMA_MODEL = "qwen3:1.7b"
$env:UNIRAG_OLLAMA_TIMEOUT = "180"
$env:UNIRAG_OLLAMA_THINK = "false"
python manage.py runserver
```

`urllib` applies the timeout to blocking socket operations rather than as a
strict total wall-clock deadline. Follow-up rewriting has its own shorter
timeout and falls back to a rule-based query when it fails.

### Embedding index compatibility

Document and query embeddings both use `BAAI/bge-m3` (1024 dimensions,
unnormalized) and are recorded in `index_manifest.json`. The model is loaded
lazily on first embedding request (`sentence_transformers` is not imported at
module load time), remains strictly offline (`local_files_only=True`,
`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`), and is cached per process with
thread-safe double-checked locking and PID-change safety. Plan for at least
**2 GB+ RAM** for the BGE-M3 process once warmed (~1.9 GB RSS measured after
the first forward pass). An older index without a manifest, or with another
model identity, is rejected rather than silently mixed with new vectors.

To explicitly rebuild an existing index, run:

```powershell
python migrate_embeddings.py --rebuild
```

The command re-embeds the chunks in `metadata.json` and preserves timestamped
backups of the previous FAISS index and metadata. It stops without replacing
anything if chunk text or vector metadata is missing. Do not run it unless the
stored chunks are complete and the resulting rebuild is intended.

Search uses FAISS `IndexFlatL2` with unnormalized BGE-M3 vectors, so returned
scores are squared Euclidean distances. The UI's `1 / (1 + distance)` value
is only a display transform, not a calibrated confidence or answerability
threshold.

## Multilingual testing

After starting the app with `python manage.py runserver`, upload a document to
the active chat and try:

- English question on an English document: `What does the document say about [topic]?`
- Hindi question on a Hindi document: `दस्तावेज़ में [विषय] के बारे में क्या बताया गया है?`
- Marathi question on a Marathi document: `दस्तऐवजात [विषय] बद्दल काय सांगितले आहे?`
- Cross-language: ask the same question in English about Hindi/Marathi content,
  then ask in Hindi or Marathi about English content.

Run deterministic pipeline tests and the local BGE-M3 retrieval tests with:

```powershell
$env:UNIRAG_DESKTOP = "1"
python manage.py test apps.RAG.tests apps.workspace.tests
python test_multilingual.py
```

The live Ollama language-and-grounding checks are opt-in because they load the
configured local model and can take several minutes:

```powershell
$env:UNIRAG_RUN_LIVE_LLM_TESTS = "1"
python test_multilingual.py
```

## Configuration

Key settings are located in `uniRAG/settings.py` and the RAG configuration modules under `apps/RAG`.

Important settings include:

- database connection details
- media upload paths
- static file paths
- embedding model selection
- chunk size and overlap values
- LLM model name and base URL

## Usage

1. Open the application in your browser.
2. Sign up or log in.
3. Navigate to the workspace dashboard.
4. Upload one or more supported documents.
5. Process the documents to extract, clean, embed, and index them.
6. Submit a question in the chat interface.
7. The system retrieves the most relevant chunks and responds using the local LLM.

## Retrieval and Generation Pipeline

UniRAG follows a standard RAG pipeline:

1. The uploaded file is detected and converted into text.
2. Text is cleaned and normalized.
3. The content is split into manageable chunks.
4. Each chunk is embedded using a shared sentence-transformer model.
5. The generated embeddings are stored in a FAISS index.
6. User queries are embedded and matched against the index.
7. Relevant chunks are ranked and assembled into a context.
8. A prompt is built and sent to the local LLM.
9. The model returns an answer grounded in the retrieved content.

## Directory Highlights

### Documents app
This app handles file detection and extraction for various formats.

### RAG app
This is the core intelligence layer, including:

- preprocessing and cleaning
- chunking configuration and implementation
- embedding generation
- FAISS storage and metadata management
- retrieval logic and prompt construction

### Workspace app
This app connects the user flow to the backend processing pipeline and manages the upload and query workflow.

## API Overview

The project exposes a set of Django routes for authentication, uploads, and chat interaction.

| Method | Route | Description |
|--------|-------|-------------|
| GET/POST | `/` | Login or signup |
| GET | `/workspace/` | Main dashboard |
| POST | `/workspace/upload/` | Upload a document |
| POST | `/workspace/done/` | Process and index uploaded files |
| POST | `/workspace/chat/` | Ask a question about indexed documents |
| GET | `/logout/` | Log out |
| GET/POST | `/forgot-password/` | Password recovery |

## Troubleshooting

### Ollama is not responding
Check that the Ollama service is running and that the selected model is installed.

### Documents are not indexed
Verify that the upload process completed successfully and that the indexing step was triggered.

### Retrieval returns poor results
Consider improving preprocessing, chunk size, overlap, or the chosen embedding model.

### Database connection errors
Confirm that your database credentials and connection settings are correct in `uniRAG/settings.py`.

## Roadmap

Potential improvements include:

- support for more document formats
- better reranking strategies
- user-specific document collections
- advanced chat history and memory
- stronger monitoring and logging
- improved frontend UX and analytics

## License

This project is licensed under the MIT license unless otherwise specified.

## Contributing

Contributions are welcome. If you would like to improve the project, please open an issue or submit a pull request with a clear description of the proposed change.

## Contact

For questions or collaboration opportunities, please reach out through the project repository or maintainers.

---

Built for local, privacy-aware document search and question answering.
