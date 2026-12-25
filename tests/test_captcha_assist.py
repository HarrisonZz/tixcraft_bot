#!/usr/bin/env python3
# encoding=utf-8
import json
import os
import shutil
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
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_retry_loop_stops_at_max_retries(self, capture, sleep):
        # Nothing can be filled and no prompt is allowed, so every attempt is
        # spent on re-capturing the image.
        assist = captcha_assist.CaptchaAssist(
            timeout_s=10, max_retries=3, auto_ocr=False, prompt_enabled=False
        )

        self.assertFalse(assist.run(MagicMock()))
        self.assertEqual(capture.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("captcha_assist.fill_captcha")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_hands_back_at_once_without_a_prompt(self, capture, fill):
        # No window is opened: the operator reads the code on the page.
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3)
        driver = MagicMock()

        self.assertFalse(assist.run(driver))
        capture.assert_called_once_with(driver, None)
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
    @patch("captcha_assist.recognize_captcha", return_value="AB12")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_uses_ocr_when_recognized(self, capture, recognize, fill):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3, auto_ocr=True, prompt_enabled=True)

        self.assertTrue(assist.run(MagicMock()))
        recognize.assert_called_once_with(b"image")
        fill.assert_called_once()

    @patch("captcha_assist.fill_captcha")
    @patch("captcha_assist.recognize_captcha", return_value=None)
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_hands_back_when_ocr_fails(self, capture, recognize, fill):
        assist = captcha_assist.CaptchaAssist(timeout_s=10, max_retries=3, auto_ocr=True, prompt_enabled=True)
        driver = MagicMock()

        self.assertFalse(assist.run(driver))
        capture.assert_called_once_with(driver, None)
        fill.assert_not_called()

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
    @patch("captcha_assist.recognize_captcha", return_value="AB12")
    @patch("captcha_assist.capture_captcha_image", return_value=b"image")
    def test_run_passes_custom_selectors(self, capture, recognize, fill):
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


    def test_ready_for_code_centres_button_and_focuses_input_without_clicking(self):
        driver = MagicMock()
        button = MagicMock()
        code_input = MagicMock()

        def find_element(by, selector):
            if selector == "#TicketForm_verifyCode":
                return code_input
            if selector == "#TicketForm_submit":
                return button
            raise NoSuchElementException()

        driver.find_element.side_effect = find_element
        driver.execute_script.return_value = {
            "focused": True, "target": "confirm button", "middle": 400,
            "viewHeight": 800, "scrollY": 900, "maxScroll": 2000, "dpr": 2,
        }

        with patch.object(bot, "driver", driver):
            self.assertTrue(bot._tixcraft_ready_for_code())

        driver.execute_script.assert_called_once()
        script, passed_button, passed_input = driver.execute_script.call_args[0]
        self.assertIn("scrollIntoView", script)
        self.assertIn("preventScroll", script)
        self.assertIs(passed_button, button)
        self.assertIs(passed_input, code_input)
        button.click.assert_not_called()
        code_input.click.assert_not_called()

    def test_ready_for_code_returns_false_when_nothing_is_there(self):
        driver = MagicMock()
        driver.find_element.side_effect = NoSuchElementException()
        driver.find_elements.return_value = []

        with patch.object(bot, "driver", driver):
            self.assertFalse(bot._tixcraft_ready_for_code())
        driver.execute_script.assert_not_called()

    def test_find_confirm_button_falls_back_to_its_label(self):
        # A form without the #TicketForm id: the selectors miss, the label hits.
        driver = MagicMock()
        driver.find_element.side_effect = NoSuchElementException()
        other = MagicMock(text="回上一頁")
        other.get_attribute.return_value = None
        confirm = MagicMock(text=" 確認張數 ")
        confirm.is_displayed.return_value = True
        driver.find_elements.return_value = [other, confirm]

        with patch.object(bot, "driver", driver):
            self.assertIs(bot._tixcraft_find_confirm_button(), confirm)
        confirm.click.assert_not_called()

        hidden = MagicMock(text="確認張數")
        hidden.is_displayed.return_value = False
        driver.find_elements.return_value = [hidden]
        with patch.object(bot, "driver", driver):
            self.assertIsNone(bot._tixcraft_find_confirm_button())

    def test_scroll_to_confirm_area_only_scrolls(self):
        driver = MagicMock()
        button = driver.find_element.return_value

        with patch.object(bot, "driver", driver):
            self.assertTrue(bot._tixcraft_scroll_to_confirm_area())

        driver.execute_script.assert_called_once()
        script = driver.execute_script.call_args[0][0]
        self.assertIn("scrollIntoView", script)
        self.assertNotIn("focus", script)
        button.click.assert_not_called()

    def test_scroll_to_confirm_area_falls_back_to_code_input(self):
        driver = MagicMock()
        code_input = MagicMock()

        def find_element(by, selector):
            if selector == "#TicketForm_verifyCode":
                return code_input
            raise NoSuchElementException()

        driver.find_element.side_effect = find_element
        with patch.object(bot, "driver", driver):
            self.assertTrue(bot._tixcraft_scroll_to_confirm_area())
        self.assertIs(driver.execute_script.call_args[0][1], code_input)

        driver.find_element.side_effect = NoSuchElementException()
        with patch.object(bot, "driver", driver):
            self.assertFalse(bot._tixcraft_scroll_to_confirm_area())

    @patch("chrome_tixcraft._run_captcha_assist", return_value=True)
    @patch("chrome_tixcraft.ticket_number_auto_fill")
    @patch("chrome_tixcraft.Select")
    def test_ticket_page_scrolls_before_filling_the_form(self, select_class, ticket_fill, run_assist):
        driver = MagicMock()
        selected_option = MagicMock()
        selected_option.text = "0"
        selected_option.get_attribute.return_value = "0"
        select_class.return_value.first_selected_option = selected_option

        calls = []
        ticket_fill.side_effect = lambda *args: calls.append("fill")
        run_assist.side_effect = lambda *args: calls.append("ocr") or True

        def scroll():
            calls.append("scroll")
            return True

        with patch.object(bot, "driver", driver), \
             patch.object(bot, "captcha_assist_enabled", True), \
             patch.object(bot, "auto_press_confirm_button_enabled", False), \
             patch("bot_modules.tixcraft._tixcraft_scroll_to_confirm_area", side_effect=scroll):
            self.assertTrue(bot.tixcraft_ticket_main("https://tixcraft.com/ticket/ticket/demo", False))
            self.assertEqual(calls, ["scroll", "fill", "ocr"])

            # Later passes on a form that is already filled leave the
            # operator's view alone.
            selected_option.text = "2"
            selected_option.get_attribute.return_value = "2"
            driver.find_element.return_value.is_selected.return_value = True
            self.assertTrue(bot.tixcraft_ticket_main("https://tixcraft.com/ticket/ticket/demo", True))

        self.assertEqual(calls, ["scroll", "fill", "ocr"])


if __name__ == "__main__":
    unittest.main()
