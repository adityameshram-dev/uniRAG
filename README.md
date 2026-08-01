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
├── .gitignore
├── manage.py
├── database.sql
├── requirement.txt
├── uniRAG/                     # Django project settings, urls
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── accounts/                # login, signup, logout
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── tests.py
│   │   ├── urls.py
│   │   ├── views.py
│   │   └── migrations/
│   │       └── __init__.py
│   ├── documents/               # extractors (pdf, docx, image, audio)
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── extractor.py
│   │   ├── models.py
│   │   └── extractors/
│   │       ├── __init__.py
│   │       ├── audio_extractor.py
│   │       ├── detector.py
│   │       ├── docx_extractor.py
│   │       ├── image_extractor.py
│   │       └── pdf_extractor.py
│   ├── RAG/                     # RAG pipeline (in progress)
│   │   ├── __init__.py
│   │   ├── admin.py
│   │   ├── apps.py
│   │   ├── models.py
│   │   ├── pipeline.py
│   │   ├── tests.py
│   │   ├── views.py
│   │   ├── chunking/
│   │   │   ├── semantic.py
│   │   │   └── token.py
│   │   ├── embeddings/
│   │   │   ├── generator.py
│   │   │   └── models.py
│   │   ├── migrations/
│   │   │   └── __init__.py
│   │   ├── preprocessing/
│   │   │   ├── cleaner.py
│   │   │   ├── language.py
│   │   │   └── metadata.py
│   │   └── vectorstore/
│   │       ├── faiss_store.py
│   │       ├── index.py
│   │       └── search.py
│   └── workspace/               # dashboard, upload, remove, done
│       ├── __init__.py
│       ├── admin.py
│       ├── apps.py
│       ├── exceptions.py
│       ├── models.py
│       ├── tests.py
│       ├── urls.py
│       ├── views.py
│       ├── migrations/
│       │   └── __init__.py
│       └── services/
│           ├── __init__.py
│           └── upload_service.py
├── media/
├── static/                      # css, js, images
│   ├── CSS/
│   │   ├── auth.css
│   │   ├── forgot.css
│   │   └── index.css
│   ├── Images/
│   │   ├── cross.png
│   │   ├── GitHub.png
│   │   ├── Google.png
│   │   ├── LinkedIn.png
│   │   └── logo/
│   │       ├── logo1.png
│   │       └── logo2.png
│   └── JS/
│       ├── auth.js
│       ├── forgot.js
│       └── index.js
└── templetes/                   # html templates
    ├── accounts/
    │   ├── auth.html
    │   └── forgot.html
    └── workspace/
        └── index.html
```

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