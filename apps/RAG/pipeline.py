from apps.RAG.preprocessing.cleaner.clean import clean_text
from apps.RAG.preprocessing.metadata import generate_metadata

def process_document(text, file_path, file_type):

    extension = file_path.suffix.lower()

    supported_extensions = [
        ".pdf",
        ".doc",
        ".docx",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".wav",
        ".mp3",
        ".m4a",
        ".webm",
    ]

    if extension in supported_extensions:
        metadata = generate_metadata(text, file_path, file_type)
        cl_text = clean_text(text,file_type)

        print(metadata)
        print(cl_text)