from pathlib import Path
import tempfile
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.documents.extractors import image_extractor


class ImageExtractorModelTests(SimpleTestCase):
    def setUp(self):
        image_extractor._blip_processor = None
        image_extractor._blip_model = None

    def tearDown(self):
        image_extractor._blip_processor = None
        image_extractor._blip_model = None

    def test_blip_loads_from_configured_local_model_directory(self):
        class FakeModel:
            def to(self, _device):
                return self

            def eval(self):
                return None

        processor = object()
        model = FakeModel()
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory)
            with (
                override_settings(BLIP_MODEL_PATH=model_path),
                patch.object(
                    image_extractor.BlipProcessor,
                    "from_pretrained",
                    return_value=processor,
                ) as load_processor,
                patch.object(
                    image_extractor.BlipForConditionalGeneration,
                    "from_pretrained",
                    return_value=model,
                ) as load_model,
                patch.object(image_extractor.torch.cuda, "is_available", return_value=False),
            ):
                loaded_processor, loaded_model = image_extractor._get_blip()

        self.assertIs(loaded_processor, processor)
        self.assertIs(loaded_model, model)
        load_processor.assert_called_once_with(str(model_path), local_files_only=True)
        load_model.assert_called_once_with(str(model_path), local_files_only=True)

    def test_blip_resolves_relative_model_path_from_project_base_dir(self):
        class FakeModel:
            def to(self, _device):
                return self

            def eval(self):
                return None

        processor = object()
        model = FakeModel()
        with tempfile.TemporaryDirectory() as directory:
            base_dir = Path(directory)
            model_path = base_dir / "models" / "blip"
            model_path.mkdir(parents=True)
            with (
                override_settings(
                    BASE_DIR=base_dir,
                    BLIP_MODEL_PATH=Path("models") / "blip",
                ),
                patch.object(
                    image_extractor.BlipProcessor,
                    "from_pretrained",
                    return_value=processor,
                ) as load_processor,
                patch.object(
                    image_extractor.BlipForConditionalGeneration,
                    "from_pretrained",
                    return_value=model,
                ) as load_model,
                patch.object(image_extractor.torch.cuda, "is_available", return_value=False),
            ):
                image_extractor._get_blip()

        load_processor.assert_called_once_with(str(model_path), local_files_only=True)
        load_model.assert_called_once_with(str(model_path), local_files_only=True)

    def test_missing_blip_model_directory_raises_typed_error_without_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_model_path = Path(directory) / "missing-blip-model"
            with (
                override_settings(BLIP_MODEL_PATH=missing_model_path),
                patch.object(image_extractor.BlipProcessor, "from_pretrained") as load_processor,
                patch.object(
                    image_extractor.BlipForConditionalGeneration,
                    "from_pretrained",
                ) as load_model,
            ):
                with self.assertRaisesRegex(
                    image_extractor.ImageModelUnavailableError,
                    "Configured local BLIP model directory does not exist",
                ):
                    image_extractor._get_blip()

            load_processor.assert_not_called()
            load_model.assert_not_called()
