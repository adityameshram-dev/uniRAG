from pathlib import Path
import logging

import torch
from PIL import Image
from transformers import BlipProcessor, BlipForConditionalGeneration
from django.conf import settings

# Local BLIP model. Loaded entirely offline (local_files_only=True) so no
# Hugging Face download happens in the Django request flow. The model and the
# EasyOCR reader are cached as module globals and reused across requests.
logger = logging.getLogger(__name__)


class ImageModelUnavailableError(RuntimeError):
    """Raised when the configured local BLIP model cannot be used."""


_reader = None
_blip_processor = None
_blip_model = None


# ============================================================
# EASY OCR
# ============================================================

def _get_reader():
    global _reader

    if _reader is None:
        import easyocr

        _reader = easyocr.Reader(["en"], gpu=False)

    return _reader


# ============================================================
# BLIP
# ============================================================

def _get_blip():
    global _blip_processor, _blip_model

    if _blip_processor is None or _blip_model is None:
        model_path = Path(settings.BLIP_MODEL_PATH).expanduser()
        if not model_path.is_absolute():
            model_path = Path(settings.BASE_DIR) / model_path
        if not model_path.is_dir():
            raise ImageModelUnavailableError(
                "Configured local BLIP model directory does not exist. "
                "Set UNIRAG_BLIP_MODEL_PATH to the installed model directory."
            )

        try:
            processor = BlipProcessor.from_pretrained(
                str(model_path),
                local_files_only=True,
            )
            model = BlipForConditionalGeneration.from_pretrained(
                str(model_path),
                local_files_only=True,
            )
        except Exception as exc:
            logger.exception("Could not load local BLIP model from %s", model_path)
            raise ImageModelUnavailableError(
                "The configured local BLIP model could not be loaded. Verify "
                "that its processor and model files are present."
            ) from exc

        device = "cuda" if torch.cuda.is_available() else "cpu"
        model = model.to(device)
        model.eval()
        _blip_processor = processor
        _blip_model = model

    return _blip_processor, _blip_model


# ============================================================
# IMAGE EXTRACTION
# ============================================================

def extract_image(file_path: Path) -> dict:
    """Extract structured text from an image.

    Returns a dict with three logical parts:

    - ``image_description``: the BLIP-generated caption of the visual content.
    - ``ocr_text``: the raw text EasyOCR detected inside the image.
    - ``combined_text``: both sources combined into the single text block that
      feeds the existing cleaning -> chunking -> embedding -> FAISS pipeline.

    The individual fields are preserved separately so image metadata can keep
    the visual description and the OCR text apart instead of storing only one
    combined string.
    """

    # --------------------------------------------------------
    # 1. OCR
    # --------------------------------------------------------

    reader = _get_reader()

    result = reader.readtext(
        str(file_path),
        detail=0
    )

    if result:
        ocr_text = "\n".join(result)
    else:
        ocr_text = ""


    # --------------------------------------------------------
    # 2. BLIP IMAGE DESCRIPTION
    # --------------------------------------------------------

    processor, model = _get_blip()

    device = next(model.parameters()).device

    image = Image.open(file_path).convert("RGB")

    inputs = processor(
        images=image,
        return_tensors="pt"
    )

    inputs = {
        key: value.to(device)
        for key, value in inputs.items()
    }

    with torch.no_grad():
        output = model.generate(
            **inputs,
            max_new_tokens=100
        )

    caption = processor.decode(
        output[0],
        skip_special_tokens=True
    )


    # --------------------------------------------------------
    # 3. COMBINE FOR UNIRAG
    # --------------------------------------------------------

    combined_text = f"""\
Image Description:
{caption}

Text Detected in Image:
{ocr_text}
""".strip()

    return {
        "image_description": caption,
        "ocr_text": ocr_text,
        "combined_text": combined_text,
    }