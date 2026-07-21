from pathlib import Path

from .extractors.pdf_extractor import extract_pdf
from .extractors.docx_extractor import extract_docx
from .extractors.image_extractor import extract_image
from .extractors.audio_extractor import extract_audio


def extract(file_path: Path) -> str:

    extension = file_path.suffix.lower()

    if extension == ".pdf":
        return extract_pdf(file_path)

    if extension in [".doc", ".docx"]:
        return extract_docx(file_path)

    if extension in [".png", ".jpg", ".jpeg", ".webp"]:
        return extract_image(file_path)

    if extension in [".wav", ".mp3", ".m4a", ".webm"]:
        return extract_audio(file_path)

    raise ValueError(f"Unsupported file type: {extension}")