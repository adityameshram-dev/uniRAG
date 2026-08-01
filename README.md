# UniRAG

Universal Retrieval-Augmented Generation System — a Django-based platform that can read PDFs, Word docs, images and audio files, and (soon) let you ask questions from them.

## About

UniRAG lets you upload different types of files — PDFs, DOCX, images, audio — and extracts text from all of them using the right tool for each format. Right now the upload + extraction part is fully working. The actual RAG part (retrieval + answering questions using an LLM) is still being built.

This is my final year diploma project.

## Status

- User login/signup/logout — done
- File upload (multiple formats, session based) — done
- PDF text extraction (PyMuPDF) — done
- DOCX text extraction (python-docx) — done
- Image OCR (EasyOCR) — done
- Audio transcription (Whisper) — done
- Vector database + embeddings — not started
- Semantic search / retrieval — not started
- LLM answer generation — not started

## Tech Stack

**Backend:** Python 3.10+, Django, MySQL (via PyMySQL)

**Extraction libraries:**
- PyMuPDF (fitz) — for PDFs
- python-docx — for Word files (paragraphs + tables)
- EasyOCR — for images
- OpenAI Whisper (tiny model) — for audio

**Frontend:** plain HTML, CSS, JS (no framework), Django templates

## How it works

1. User uploads a file from the dashboard.
2. File gets saved and tracked in the session.
3. On clicking "Done", the extractor checks the file extension and sends it to the right extractor (PDF / DOCX / Image / Audio).
4. Extracted text will later be chunked, embedded and stored for the RAG pipeline (in progress).

## Folder Structure

```
uniRAG/
├── apps/
│   ├── accounts/
│   │   ├── migrations/
│   │   ├── templatetags/
│   │   │   ├── __init__.py
│   │   │   └── user_icon.py
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   └── views.py
│   │
│   ├── documents/
│   │   ├── extractors/
│   │   │   ├── __init__.py
│   │   │   ├── audio_extractor.py
│   │   │   ├── detector.py
│   │   │   ├── docx_extractor.py
│   │   │   ├── image_extractor.py
│   │   │   └── pdf_extractor.py
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── extractor.py
│   │   └── models.py
│   │
│   ├── RAG/
│   │   ├── chunking/
│   │   │   ├── chunk_config.py
│   │   │   └── chunk.py
│   │   ├── embeddings/
│   │   │   ├── embedding_model.py
│   │   │   └── generator.py
│   │   ├── preprocessing/
│   │   │   ├── language.py
│   │   │   ├── metadata.py
│   │   │   └── cleaner/
│   │   │       ├── __init__.py
│   │   │       ├── audio.py
│   │   │       ├── clean.py
│   │   │       ├── common.py
│   │   │       ├── docx.py
│   │   │       ├── image.py
│   │   │       └── pdf.py
│   │   ├── vectorstore/
│   │   │   ├── faiss_store.py
│   │   │   ├── index.py
│   │   │   └── search.py
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── pipeline.py
│   │   ├── tests.py
│   │   └── views.py
│   │
│   └── workspace/
│       ├── services/
│       │   └── upload_service.py
│       ├── __init__.py
│       ├── admin.py
│       ├── apps.py
│       ├── exceptions.py
│       ├── models.py
│       ├── tests.py
│       ├── urls.py
│       └── views.py
│
├── media/
│   └── uploads/
│       └── 4/
│
├── static/
│   ├── CSS/
│   ├── Images/
│   └── JS/
│       ├── auth.js
│       ├── dataprivacy.js
│       ├── forgot.js
│       ├── help.js
│       ├── history.js
│       ├── index.js
│       ├── myprofile.js
│       └── settings.js
│
├── templetes/
│   ├── accounts/
│   │   ├── auth.html
│   │   └── forgot.html
│   └── workspace/
│       ├── dataprivacy.html
│       ├── help.html
│       ├── history.html
│       ├── index.html
│       ├── myprofile.html
│       └── settings.html
│
├── uniRAG/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
│
├── database.sql
├── manage.py
├── README.md
└── requirements.txt
...

## Setup

```bash
git clone https://github.com/yourusername/uniRAG.git
cd uniRAG

python -m venv venv
venv\Scripts\activate        # windows
# source venv/bin/activate   # linux/mac

pip install -r requirements.txt
```

Create the database:

```bash
mysql -u root -p < database.sql
```

Update DB credentials in `uniRAG/settings.py` if needed:

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': 'uniRAG_DB',
        'USER': 'root',
        'PASSWORD': 'your_password',
        'HOST': 'localhost',
        'PORT': '3306',
    }
}
```

Then run:

```bash
python manage.py migrate
python manage.py collectstatic
python manage.py runserver
```

Visit `http://127.0.0.1:8000`

## Usage

1. Sign up / log in.
2. Go to workspace and upload files (PDF, DOCX, image, or audio).
3. Click "Done" to extract text from all uploaded files.
4. Check index stats to see how many files of each type have been processed.
5. Ask questions in chat (this part is still under development).

## API Routes

| Method | URL | What it does |
|---|---|---|
| GET/POST | `/` | Login / signup |
| GET | `/workspace/` | Main dashboard |
| POST | `/workspace/upload/` | Upload a file |
| POST | `/workspace/remove/` | Remove a file |
| POST | `/workspace/done/` | Run extraction on pending files |
| GET | `/logout/` | Logout |
| GET/POST | `/forgot-password/` | Password reset |

## What's next

- Embeddings + vector DB (FAISS/ChromaDB)
- Semantic search over documents
- Connect a local LLM for answering questions
- Save documents to DB instead of just session
- Basic tests

## License

MIT