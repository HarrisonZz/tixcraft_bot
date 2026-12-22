#!/usr/bin/env python3
# encoding=utf-8
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from selenium.common.exceptions import ElementClickInterceptedException, NoSuchElementException

import captcha_assist
import chrome_tixcraft as bot


class CaptchaSampleLoggingTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.mkdtemp(prefix="captcha-samples-")
        self._previous = os.environ.get(captcha_assist.CAPTCHA_SAMPLE_DIR_ENV)
        os.environ[captcha_assist.CAPTCHA_SAMPLE_DIR_ENV] = self._dir
        captcha_assist._flush_samples()

    def tearDown(self):
        captcha_assist._flush_samples()
        if self._previous is None:
            os.environ.pop(captcha_assist.CAPTCHA_SAMPLE_DIR_ENV, None)
        else:
            os.environ[captcha_assist.CAPTCHA_SAMPLE_DIR_ENV] = self._previous
        shutil.rmtree(self._dir, ignore_errors=True)

    def _records(self):
        path = os.path.join(self._dir, "samples.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as log_file:
            return [json.loads(line) for line in log_file if line.strip()]

    def test_records_image_and_recognized_code(self):
        engine = MagicMock()
        engine.classification.return_value = "aB3d"

        self.assertEqual(captcha_assist.recognize_captcha(b"image-bytes", engine=engine), "aB3d")
        captcha_assist._flush_samples()

        records = self._records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["raw"], "aB3d")
        self.assertEqual(records[0]["code"], "aB3d")
        self.assertEqual(records[0]["variant"], 0)
        self.assertTrue(records[0]["image_saved"])
        with open(os.path.join(self._dir, records[0]["image"]), "rb") as image_file:
            self.assertEqual(image_file.read(), b"image-bytes")

    def test_records_every_variant_when_nothing_is_readable(self):
        engine = MagicMock()
        engine.classification.return_value = "!!"
        with patch.object(captcha_assist, "_preprocess_variants", return_value=[b"v0", b"v1", b"v2"]):
            self.assertIsNone(captcha_assist.recognize_captcha(b"image-bytes", engine=engine))
        captcha_assist._flush_samples()

        records = self._records()
        self.assertEqual([record["variant"] for record in records], [0, 1, 2])
        self.assertEqual(len({record["image_id"] for record in records}), 1)
        # The picture is stored once per image, not once per variant.
        self.assertEqual(sum(1 for record in records if record["image_saved"]), 1)
        self.assertTrue(all(record["code"] is None for record in records))

    def test_logging_is_off_without_the_env_var(self):
        os.environ.pop(captcha_assist.CAPTCHA_SAMPLE_DIR_ENV, None)
        engine = MagicMock()
        engine.classification.return_value = "aB3d"

        self.assertEqual(captcha_assist.recognize_captcha(b"image-bytes", engine=engine), "aB3d")
        captcha_assist._flush_samples()

        self.assertEqual(self._records(), [])


class CaptchaAssistTests(unittest.TestCase):
    def test_capture_returns_png_bytes(self):
        driver = MagicMock()
        image = driver.find_element.return_value
        image.screenshot_as_png = b"png-data"

        self.assertEqual(captcha_assist.capture_captcha_image(driver), b"png-data")
        driver.execute_script.assert_called_once()

    def test_capture_returns_none_when_image_is_missing(self):
        driver = MagicMock()
        driver.find_element.side_effect = NoSuchElementException()

        self.assertIsNone(captcha_assist.capture_captcha_image(driver))
        self.assertEqual(driver.find_element.call_count, len(captcha_assist.CAPTCHA_IMAGE_SELECTORS))

    def test_capture_uses_next_selector_after_empty_screenshot(self):
        driver = MagicMock()
        empty_image = MagicMock()
        empty_image.screenshot_as_png = b""
        usable_image = MagicMock()
        usable_image.screenshot_as_png = b"png-data"
        driver.find_element.side_effect = [empty_image, usable_image]

        self.assertEqual(captcha_assist.capture_captcha_image(driver), b"png-data")
        self.assertEqual(driver.find_element.call_count, 2)

    @patch("captcha_assist._prompt_with_tk", return_value="  AB12  ")
    def test_prompt_returns_stripped_text(self, prompt):
        self.assertEqual(captcha_assist.prompt_user_for_code(b"image", 60), "AB12")
        prompt.assert_called_once_with(b"image", 60)

    @patch("captcha_assist._prompt_with_cli")
    @patch("captcha_assist._prompt_with_tk", return_value=None)
    def test_prompt_returns_none_on_timeout(self, tk_prompt, cli_prompt):
        # The Tk window returns None when its countdown expires.
        self.assertIsNone(captcha_assist.prompt_user_for_code(b"image", 1))
        tk_prompt.assert_called_once_with(b"image", 1)
        cli_prompt.assert_not_called()

    @patch("captcha_assist._read_cli_line", return_value="  xy9  ")
    @patch("captcha_assist._prompt_with_tk", side_effect=RuntimeError("no display"))
    def test_prompt_cli_fallback_returns_stripped_text(self, tk_prompt, read_line):
        self.assertEqual(captcha_assist.prompt_user_for_code(b"image", 5), "xy9")
        read_line.assert_called_once_with(5)

    @patch("captcha_assist._prompt_with_cli", return_value=None)
    @patch("captcha_assist._prompt_with_tk", side_effect=RuntimeError("no display"))
    def test_prompt_returns_none_on_fallback_cancel(self, tk_prompt, cli_prompt):
        self.assertIsNone(captcha_assist.prompt_user_for_code(b"image", 1))
        tk_prompt.assert_called_once_with(b"image", 1)
        cli_prompt.assert_called_once_with(b"image", 1)

    @unittest.skipIf(captcha_assist.os.name == "nt", "POSIX terminal behavior")
    def test_cli_read_honors_timeout(self):
        with patch("captcha_assist.select.select", return_value=([], [], [])) as wait_for_input:
            self.assertIsNone(captcha_assist._read_cli_line(7))
        wait_for_input.assert_called_once_with([captcha_assist.sys.stdin], [], [], 7)

    @unittest.skipIf(captcha_assist.os.name == "nt", "POSIX terminal behavior")
    def test_cli_read_returns_available_line(self):
        stdin = MagicMock()
        stdin.readline.return_value = "AB12\n"
        with patch.object(captcha_assist.sys, "stdin", stdin), patch(
            "captcha_assist.select.select", return_value=([stdin], [], [])
        ):
            self.assertEqual(captcha_assist._read_cli_line(5), "AB12\n")

    def test_fill_returns_true_when_value_matches(self):
        driver = MagicMock()
        verify_input = driver.find_element.return_value
        verify_input.get_attribute.return_value = "AB12"

        self.assertTrue(captcha_assist.fill_captcha(driver, "AB12"))
        verify_input.clear.assert_called_once_with()
        verify_input.send_keys.assert_called_once_with("AB12")

    def test_capture_prefers_canvas_data_url_when_available(self):
        driver = MagicMock()
        driver.execute_script.return_value = "data:image/png;base64,cG5nLWNhbnZhcw=="

        self.assertEqual(captcha_assist.capture_captcha_image(driver), b"png-canvas")
        driver.execute_script.assert_called_once()

    def test_fill_falls_back_to_js_when_click_intercepted(self):
        driver = MagicMock()
        verify_input = driver.find_element.return_value
        verify_input.click.side_effect = ElementClickInterceptedException("banner overlay")
        verify_input.get_attribute.return_value = "AB12"

        self.assertTrue(captcha_assist.fill_captcha(driver, "AB12"))
        driver.execute_script.assert_called_once()

    def test_fill_falls_back_to_js_when_keys_are_dropped_silently(self):
        driver = MagicMock()
        verify_input = driver.find_element.return_value
        state = {"value": ""}

        def get_attribute(name):
            return state["value"] if name == "value" else None

        def execute_script(script, element, code):
            state["value"] = code

        verify_input.get_attribute.side_effect = get_attribute
        driver.execute_script.side_effect = execute_script

        # send_keys reports success but the field stays empty, as on a page
        # that swallows keydown or a window that is not in the foreground.
        self.assertTrue(captcha_assist.fill_captcha(driver, "aB3d"))
        driver.execute_script.assert_called_once()
        verify_input.send_keys.assert_called_once_with("aB3d")

    def test_fill_returns_false_when_value_differs(self):
        driver = MagicMock()
        driver.find_element.return_value.get_attribute.return_value = "AB1"

        self.assertFalse(captcha_assist.fill_captcha(driver, "AB12"))

    @patch("captcha_assist.time.sleep")
    @patch("captcha_assist.fill_captcha", return_value=False)
    @patch("captcha_assist.prompt_user_for_code", return_value="AB12")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_retry_loop_stops_at_max_retries(self, capture, prompt, fill, sleep):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3)

        self.assertFalse(assist.run(MagicMock()))
        self.assertEqual(capture.call_count, 3)
        self.assertEqual(prompt.call_count, 3)
        self.assertEqual(fill.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("captcha_assist.fill_captcha")
    @patch("captcha_assist.prompt_user_for_code", return_value=None)
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_user_cancel_stops_without_retrying_or_filling(self, capture, prompt, fill):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3)
        driver = MagicMock()

        self.assertFalse(assist.run(driver))
        capture.assert_called_once_with(driver, None)
        prompt.assert_called_once_with(b"image", 10)
        fill.assert_not_called()

    @patch("chrome_tixcraft._run_captcha_assist", return_value=True)
    @patch("chrome_tixcraft.ticket_number_auto_fill")
    @patch("chrome_tixcraft.Select")
    def test_purchase_flow_runs_assist_when_enabled(self, select_class, ticket_fill, run_assist):
        driver = MagicMock()
        form_select = driver.find_element.return_value
        selected_option = MagicMock()
        selected_option.text = "0"
        selected_option.get_attribute.return_value = "0"
        select_class.return_value.first_selected_option = selected_option

        with patch.object(bot, "driver", driver), patch.object(bot, "captcha_assist_enabled", True), patch.object(bot, "auto_press_confirm_button_enabled", False):
            self.assertTrue(bot.tixcraft_ticket_main("https://tixcraft.com/ticket/ticket/demo", False))

        ticket_fill.assert_called_once_with("https://tixcraft.com/ticket/ticket/demo", form_select)
        run_assist.assert_called_once_with(driver)

    @patch("chrome_tixcraft.CaptchaAssist")
    def test_feature_is_skipped_when_disabled(self, assist_class):
        with patch.object(bot, "captcha_assist_enabled", False), patch.object(bot, "captcha_auto_ocr_enabled", False):
            self.assertIsNone(bot._run_captcha_assist(MagicMock()))
        assist_class.assert_not_called()

    def test_normalize_code_filters_and_preserves_case(self):
        self.assertEqual(captcha_assist._normalize_code("  aB12 "), "aB12")
        self.assertEqual(captcha_assist._normalize_code("A1b2C3"), "A1b2C3")
        self.assertIsNone(captcha_assist._normalize_code("abc"))
        self.assertIsNone(captcha_assist._normalize_code("abcdefg"))
        self.assertIsNone(captcha_assist._normalize_code(""))
        self.assertIsNone(captcha_assist._normalize_code(None))

    def test_recognize_captcha_returns_normalized_code(self):
        engine = MagicMock()
        engine.classification.return_value = "aB12"

        self.assertEqual(captcha_assist.recognize_captcha(b"image", engine=engine), "aB12")

    def test_preprocess_yields_contrast_then_raw(self):
        from io import BytesIO

        from PIL import Image

        buffer = BytesIO()
        Image.new("RGB", (120, 100), (30, 90, 200)).save(buffer, format="PNG")
        raw = buffer.getvalue()

        variants = list(captcha_assist._preprocess_variants(raw))

        # The grayscale version is the better reader and the chain stops at the
        # first valid code, so it has to come first.
        self.assertEqual(len(variants), 2)
        self.assertNotEqual(variants[0], raw)
        self.assertEqual(variants[1], raw)

    def test_recognize_captcha_tries_variants_until_valid(self):
        engine = MagicMock()
        engine.classification.side_effect = ["??", "aB12"]

        with patch("captcha_assist._preprocess_variants", return_value=[b"v1", b"v2"]):
            self.assertEqual(captcha_assist.recognize_captcha(b"image", engine=engine), "aB12")
        self.assertEqual(engine.classification.call_count, 2)

    def test_recognize_captcha_returns_none_when_engine_missing(self):
        with patch("captcha_assist._get_ocr_engine", return_value=(None, RuntimeError("no ddddocr"))):
            self.assertIsNone(captcha_assist.recognize_captcha(b"image"))

    def test_recognize_captcha_returns_none_when_all_variants_invalid(self):
        engine = MagicMock()
        engine.classification.side_effect = ["!!!", "???"]
        with patch("captcha_assist._preprocess_variants", return_value=[b"v1", b"v2"]):
            self.assertIsNone(captcha_assist.recognize_captcha(b"image", engine=engine))

    @patch("captcha_assist.fill_captcha", return_value=True)
    @patch("captcha_assist.prompt_user_for_code")
    @patch("captcha_assist.recognize_captcha", return_value="AB12")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_uses_ocr_without_prompting_when_recognized(self, capture, recognize, prompt, fill):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3, auto_ocr=True, prompt_enabled=True)

        self.assertTrue(assist.run(MagicMock()))
        recognize.assert_called_once_with(b"image")
        prompt.assert_not_called()
        fill.assert_called_once()

    @patch("captcha_assist.fill_captcha", return_value=True)
    @patch("captcha_assist.prompt_user_for_code", return_value="MANUAL")
    @patch("captcha_assist.recognize_captcha", return_value=None)
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_falls_back_to_prompt_when_ocr_fails(self, capture, recognize, prompt, fill):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3, auto_ocr=True, prompt_enabled=True)

        self.assertTrue(assist.run(MagicMock()))
        prompt.assert_called_once_with(b"image", 10)

    def test_capture_uses_custom_selectors(self):
        driver = MagicMock()
        driver.find_element.side_effect = NoSuchElementException()

        self.assertIsNone(
            captcha_assist.capture_captcha_image(driver, captcha_assist.KHAM_CAPTCHA_IMAGE_SELECTORS)
        )
        self.assertEqual(driver.find_element.call_count, len(captcha_assist.KHAM_CAPTCHA_IMAGE_SELECTORS))

    def test_fill_uses_custom_selector(self):
        driver = MagicMock()
        verify_input = driver.find_element.return_value
        verify_input.get_attribute.return_value = "AB12"

        self.assertTrue(captcha_assist.fill_captcha(driver, "AB12", captcha_assist.KHAM_VERIFY_CODE_SELECTOR))
        driver.find_element.assert_called_once()

    @patch("captcha_assist.fill_captcha", return_value=True)
    @patch("captcha_assist.prompt_user_for_code")
    @patch("captcha_assist.recognize_captcha", return_value="AB12")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_passes_custom_selectors(self, capture, recognize, prompt, fill):
        assist = captcha_assist.CaptchaAssist(
            timeout_s=10,
            max_retries=3,
            auto_ocr=True,
            prompt_enabled=True,
            image_selectors=captcha_assist.KHAM_CAPTCHA_IMAGE_SELECTORS,
            input_selector=captcha_assist.KHAM_VERIFY_CODE_SELECTOR,
        )

        self.assertTrue(assist.run(MagicMock()))
        capture.assert_called_once()
        self.assertEqual(capture.call_args[0][1], captcha_assist.KHAM_CAPTCHA_IMAGE_SELECTORS)
        fill.assert_called_once()
        self.assertEqual(fill.call_args[0][2], captcha_assist.KHAM_VERIFY_CODE_SELECTOR)



class OcrEngineSelectionTests(unittest.TestCase):
    """The beta model is preferred, and a failure never disables OCR outright."""

    def setUp(self):
        self._engine = captcha_assist._ocr_engine
        self._error = captcha_assist._ocr_engine_error
        captcha_assist._ocr_engine = None
        captcha_assist._ocr_engine_error = None

    def tearDown(self):
        captcha_assist._ocr_engine = self._engine
        captcha_assist._ocr_engine_error = self._error

    @staticmethod
    def _fake_ddddocr(*accepted):
        """A stand-in ddddocr module that only accepts the given argument sets."""
        module = MagicMock()
        module.calls = []

        def factory(**kwargs):
            module.calls.append(kwargs)
            if kwargs in accepted:
                return MagicMock()
            raise TypeError("unexpected keyword argument")

        module.DdddOcr.side_effect = factory
        return module

    def test_beta_model_is_preferred(self):
        module = self._fake_ddddocr({"beta": True, "show_ad": False})

        with patch.dict(sys.modules, {"ddddocr": module}):
            engine, error = captcha_assist._get_ocr_engine()

        self.assertIsNotNone(engine)
        self.assertIsNone(error)
        self.assertEqual(module.calls, [{"beta": True, "show_ad": False}])

    def test_falls_back_when_beta_is_rejected(self):
        module = self._fake_ddddocr({"show_ad": False})

        with patch.dict(sys.modules, {"ddddocr": module}):
            engine, error = captcha_assist._get_ocr_engine()

        self.assertIsNotNone(engine)
        self.assertIsNone(error)
        self.assertEqual(module.calls, [{"beta": True, "show_ad": False}, {"show_ad": False}])

    def test_reports_the_error_when_every_attempt_fails(self):
        module = self._fake_ddddocr()

        with patch.dict(sys.modules, {"ddddocr": module}):
            engine, error = captcha_assist._get_ocr_engine()

        self.assertIsNone(engine)
        self.assertIsInstance(error, TypeError)
        self.assertEqual(len(module.calls), 3)


if __name__ == "__main__":
    unittest.main()
