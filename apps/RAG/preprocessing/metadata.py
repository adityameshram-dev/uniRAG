# apps/RAG/preprocessing/metadata.py

from pathlib import Path
from datetime import datetime
import os
import re
import pymupdf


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
        document = pymupdf.open(file_path)
        pages = len(document)
        document.close()
        return pages

    elif extension in [".png", ".jpg", ".jpeg"]:
        return 1

    else:
        return None


def get_upload_date():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_MARATHI_MARKERS = {
    "आहे", "आणि", "काय", "नाही", "म्हणजे", "होते", "केले", "त्यामुळे",
    "यामुळे", "अशी", "असे", "मध्ये", "साठी", "करून", "त्यांचे",
}
_HINDI_MARKERS = {
    "है", "और", "क्या", "नहीं", "था", "थे", "करने", "किया", "इसलिए",
    "द्वारा", "में", "लिए", "उन्होंने", "उनका",
}

def get_language(file_path, extracted_text=None):
    """
    Detect the language of a document using its extracted text.
    Returns: english, hindi, marathi, or unknown.
    """

    if not extracted_text or len(extracted_text.strip()) < 30:
        return "unknown"

    sample = extracted_text[:10000]
    devanagari_count = len(_DEVANAGARI.findall(sample))
    latin_count = sum(char.isascii() and char.isalpha() for char in sample)
    words = set(re.findall(r"[\u0900-\u097f]+", sample))
    if devanagari_count:
        marathi_score = len(words & _MARATHI_MARKERS)
        hindi_score = len(words & _HINDI_MARKERS)
        if marathi_score > hindi_score:
            return "marathi"
        if hindi_score > marathi_score:
            return "hindi"
        return "unknown"

    if latin_count >= 30:
        return "english"
    return "unknown"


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
        "language": get_language(file_path,text),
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
