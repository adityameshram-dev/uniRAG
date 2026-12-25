from pathlib import Path

from django.conf import settings


def get_vectorstore_path(*parts: str | Path) -> Path:
    return Path(settings.VECTORSTORE_DIR).joinpath(*parts)
