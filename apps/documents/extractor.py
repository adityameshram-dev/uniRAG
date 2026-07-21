from pathlib import Path


def extract(file_path: Path) -> str:
    extension = file_path.suffix.lower()

    if extension == ".pdf":
        from .extractors.pdf_extractor import extract_pdf
        return extract_pdf(file_path)

    if extension in [".doc", ".docx"]:
        from .extractors.docx_extractor import extract_docx
        return extract_docx(file_path)

    if extension in [".png", ".jpg", ".jpeg", ".webp"]:
        from .extractors.image_extractor import extract_image
        return extract_image(file_path)

    if extension in [".wav", ".mp3", ".m4a", ".webm"]:
        from .extractors.audio_extractor import extract_audio
        return extract_audio(file_path)

    raise ValueError(f"Unsupported file type: {extension}")