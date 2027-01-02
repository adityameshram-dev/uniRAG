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


class PDFPasswordHandlingTests(SimpleTestCase):
    @staticmethod
    def _make_pdf(path: Path, text: str, **save_kwargs) -> Path:
        import pymupdf

        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), text, fontsize=12)
        document.save(str(path), **save_kwargs)
        document.close()
        return path

    def test_normal_pdf_extracts_text(self):
        from apps.documents.extractors.pdf_extractor import extract_pdf_pages

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(Path(directory) / "normal.pdf", "Hello normal PDF")
            pages = extract_pdf_pages(pdf_path)

        self.assertEqual(len(pages), 1)
        self.assertIn("Hello normal PDF", pages[0])

    def test_password_protected_pdf_raises_dedicated_error_without_internal_message(self):
        import pymupdf
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(
                Path(directory) / "secret.pdf",
                "Confidential content",
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="secret123",
                owner_pw="owner123",
            )
            with self.assertRaises(pdf_extractor.PDFPasswordProtectedError) as ctx:
                pdf_extractor.extract_pdf_pages(pdf_path)

        message = str(ctx.exception)
        self.assertIn("password-protected", message.lower())
        self.assertNotIn("document closed", message.lower())
        self.assertNotIn(str(pdf_path), message)

    def test_incorrect_password_raises_specific_error(self):
        import pymupdf
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(
                Path(directory) / "secret.pdf",
                "Confidential content",
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="secret123",
                owner_pw="owner123",
            )
            with self.assertRaises(pdf_extractor.PDFIncorrectPasswordError) as ctx:
                pdf_extractor.extract_pdf_pages(pdf_path, password="wrong-password")

        self.assertIn("incorrect", str(ctx.exception).lower())

    def test_correct_password_extracts_protected_pdf(self):
        import pymupdf
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(
                Path(directory) / "secret.pdf",
                "Unlocked secret content",
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                user_pw="secret123",
                owner_pw="owner123",
            )
            pages = pdf_extractor.extract_pdf_pages(pdf_path, password="secret123")

        self.assertEqual(len(pages), 1)
        self.assertIn("Unlocked secret content", pages[0])

    def test_encrypted_pdf_with_restricted_permissions_raises_unsupported_encryption(self):
        import pymupdf
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(
                Path(directory) / "restricted.pdf",
                "Restricted text content",
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="owner123",
                permissions=0,
            )
            with self.assertRaises(pdf_extractor.PDFUnsupportedEncryptionError) as ctx:
                pdf_extractor.extract_pdf_pages(pdf_path)

        message = str(ctx.exception)
        self.assertIn("encryption", message.lower())
        self.assertNotIn(str(pdf_path), message)

    def test_corrupt_pdf_raises_sanitized_pdf_extraction_error(self):
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "corrupt.pdf"
            pdf_path.write_bytes(b"not actually a pdf")
            with self.assertRaises(pdf_extractor.PDFExtractionError) as ctx:
                pdf_extractor.extract_pdf_pages(pdf_path)

        message = str(ctx.exception)
        self.assertNotIn(str(pdf_path), message)
        self.assertNotIn("Temp", message)


class PDFSingleExtractionTests(SimpleTestCase):
    @staticmethod
    def _make_pdf(path: Path, page_texts: list[str], with_table: bool = False) -> Path:
        import pymupdf

        document = pymupdf.open()
        for idx, text in enumerate(page_texts, start=1):
            page = document.new_page()
            if text:
                page.insert_text((72, 72), text, fontsize=11)
            if with_table:
                x0, y0, cw, rh = 72, 200, 120, 22
                for r in range(3):
                    page.draw_line((x0, y0 + r * rh), (x0 + 2 * cw, y0 + r * rh))
                for c in range(3):
                    page.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + 2 * rh))
                page.insert_text((x0 + 4, y0 + 15), f"HeaderA-{idx}", fontsize=9)
                page.insert_text((x0 + cw + 4, y0 + 15), f"HeaderB-{idx}", fontsize=9)
                page.insert_text((x0 + 4, y0 + rh + 15), f"ValA-{idx}", fontsize=9)
                page.insert_text((x0 + cw + 4, y0 + rh + 15), f"ValB-{idx}", fontsize=9)
        document.save(str(path))
        document.close()
        return path

    def test_extract_with_pages_opens_pdf_once_and_preserves_pages_and_tables(self):
        import pymupdf
        from apps.documents.extractor import extract_with_pages

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(
                Path(directory) / "multi.pdf",
                ["Page one alpha text", "Page two beta text", "Page three gamma text"],
                with_table=True,
            )
            real_open = pymupdf.open
            open_count = 0

            def counting_open(*args, **kwargs):
                nonlocal open_count
                open_count += 1
                return real_open(*args, **kwargs)

            with patch("pymupdf.open", side_effect=counting_open):
                text, pages = extract_with_pages(pdf_path)

        self.assertEqual(open_count, 1)
        self.assertEqual(len(pages), 3)
        self.assertIn("Page one alpha text", pages[0])
        self.assertIn("Page two beta text", pages[1])
        self.assertIn("Page three gamma text", pages[2])
        self.assertEqual(text, "\n\n".join(pages))

    def test_extract_with_pages_handles_multicolumn_image_and_empty_pdf(self):
        import pymupdf
        from apps.documents.extractor import extract_with_pages

        with tempfile.TemporaryDirectory() as directory:
            multi_col = Path(directory) / "cols.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((50, 72), "Left column entry", fontsize=11)
            page.insert_text((320, 72), "Right column entry", fontsize=11)
            # Tiny 1x1 RGB PNG image embedded on page
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 2), False)
            pix.clear_with(200)
            page.insert_image(pymupdf.Rect(50, 120, 90, 160), pixmap=pix)
            doc.save(str(multi_col))
            doc.close()

            empty_pdf = self._make_pdf(Path(directory) / "empty.pdf", [""])

            real_open = pymupdf.open
            counts = []

            def counting_open(*args, **kwargs):
                counts.append(args[0])
                return real_open(*args, **kwargs)

            with patch("pymupdf.open", side_effect=counting_open):
                col_text, col_pages = extract_with_pages(multi_col)
                empty_text, empty_pages = extract_with_pages(empty_pdf)

        self.assertEqual(len(counts), 2)
        self.assertEqual(len(col_pages), 1)
        self.assertIn("Left column entry", col_text)
        self.assertIn("Right column entry", col_text)
        self.assertEqual(len(empty_pages), 1)
        self.assertEqual(empty_text.strip(), "")

    def test_extract_with_pages_returns_none_pages_for_non_pdf(self):
        from apps.documents import extractor

        with tempfile.TemporaryDirectory() as directory:
            docx_path = Path(directory) / "sample.docx"
            docx_path.write_bytes(b"placeholder")
            with patch.object(extractor, "extract", return_value="DOCX content") as mock_extract:
                text, pages = extractor.extract_with_pages(docx_path)

        mock_extract.assert_called_once_with(docx_path)
        self.assertEqual(text, "DOCX content")
        self.assertIsNone(pages)

    def test_extract_pdf_pages_handles_mid_extraction_errors_safely(self):
        from apps.documents.extractors import pdf_extractor

        with tempfile.TemporaryDirectory() as directory:
            pdf_path = self._make_pdf(Path(directory) / "mid_err.pdf", ["Readable"])

            with patch.object(
                pdf_extractor,
                "_extract_page_with_tables",
                side_effect=ValueError("document closed or encrypted"),
            ):
                with self.assertRaises(pdf_extractor.PDFUnsupportedEncryptionError) as ctx_enc:
                    pdf_extractor.extract_pdf_pages(pdf_path)
                self.assertIsNone(ctx_enc.exception.__cause__)

            with patch.object(
                pdf_extractor,
                "_extract_page_with_tables",
                side_effect=RuntimeError(f"boom on {pdf_path}"),
            ):
                with self.assertRaises(pdf_extractor.PDFExtractionError) as ctx_gen:
                    pdf_extractor.extract_pdf_pages(pdf_path)
                self.assertIsNone(ctx_gen.exception.__cause__)
                self.assertNotIn(str(pdf_path), str(ctx_gen.exception))
