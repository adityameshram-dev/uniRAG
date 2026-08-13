# apps/RAG/preprocessing/metadata.py

from pathlib import Path
from datetime import datetime
import os
import fitz


def get_filename(file_path):
    return Path(file_path).name


def get_extension(file_path):
    return Path(file_path).suffix.lower()


def get_file_size_mb(file_path):
    size = os.path.getsize(file_path)
    return round(size / (1024 * 1024), 2)

def count_pages(file_path):
    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        document = fitz.open(file_path)
        pages = len(document)
        document.close()
        return pages

    elif extension in [".png", ".jpg", ".jpeg"]:
        return 1

    else:
        return None


def get_upload_date():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_language(file_path):
    return "english"


def count_words(text):
    return len(text.split())


def count_characters(text):
    return len(text)


def generate_metadata(text, file_path, file_type, user_id=None, chat_id=None, image_data=None, original_name=None):
    
    metadata = {
        "filename": get_filename(file_path),
        "original_name": original_name or get_filename(file_path),
        "extension": get_extension(file_path),
        "document_type": file_type,
        "file_size_mb": get_file_size_mb(file_path),
        "pages": count_pages(file_path),
        "total_pages": count_pages(file_path),
        "upload_date": get_upload_date(),
        "language": get_language(file_path),
        "word_count": count_words(text),
        "character_count": count_characters(text),
        "user_id": user_id,
        "chat_id": chat_id,
    }

    # Image-specific fields. The BLIP description and OCR text are kept
    # logically separate from the combined text that feeds chunking/embedding.
    # Only applied for image uploads; all other file types keep the existing
    # metadata behaviour.
    if file_type == "image" and isinstance(image_data, dict):
        metadata["image_description"] = image_data.get("image_description")
        metadata["ocr_text"] = image_data.get("ocr_text")
        metadata["combined_text"] = image_data.get("combined_text", text)

    return metadata
