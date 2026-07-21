from pathlib import Path

import whisper

model = whisper.load_model("tiny")


def extract_audio(file_path: Path) -> str:

    result = model.transcribe(
        str(file_path),
        fp16=False,
    )

    print(result["text"].strip())
    return result["text"].strip()