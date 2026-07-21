from pathlib import Path
import easyocr

reader = easyocr.Reader(["en"], gpu=False)


def extract_image(file_path: Path) -> str:
    result = reader.readtext(
        str(file_path),
        detail=0
    )

    if not result:
        return ""

    print("\n".join(result))
    return "\n".join(result)