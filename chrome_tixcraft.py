#!/usr/bin/env python3
#encoding=utf-8
"""Main entry point and runtime facade for the ticketing bot.

Site-specific automation logic is organized under ``bot_modules/``:
  - bot_modules.common      : shared constants, parsing, and DOM helpers
  - bot_modules.config      : settings.json loading and normalization
  - bot_modules.driver      : WebDriver setup, pause control, Cloudflare/dialog checks
  - bot_modules.tixcraft    : Tixcraft (拓元) flows
  - bot_modules.kktix       : KKTIX flows
  - bot_modules.kham        : KHAM (寬宏售票) flows
  - bot_modules.other_sites : FamiTicket, Urbtix, Cityline, Facebook helpers
"""

import logging
import os
import sys
import time
from datetime import datetime

from selenium import webdriver
from selenium.common.exceptions import (
    NoAlertPresentException,
    NoSuchWindowException,
    UnexpectedAlertPresentException,
)
from selenium.webdriver.support.ui import Select

from captcha_assist import (
    CaptchaAssist,
    KHAM_CAPTCHA_IMAGE_SELECTORS,
    KHAM_VERIFY_CODE_SELECTOR,
    warm_up_ocr,
)

from bot_modules.common import (
    CONST_APP_VERSION,
    CONST_FROM_BOTTOM_TO_TOP,
    CONST_FROM_TOP_TO_BOTTOM,
    CONST_RANDOM,
    CONST_SELECT_OPTIONS_ARRAY,
    CONST_SELECT_OPTIONS_DEFAULT,
    CONST_SELECT_ORDER_DEFAULT,
    _is_blank_page,
    _is_driver_closed_error,
    _kktix_parse_positive_int,
    _normalize_kktix_match_text,
    _parse_keywords,
    _select_target_index,
    convert_string_to_pattern,
    find_between,
    get_answer_list_by_question,
)
from bot_modules.config import parse_config
from bot_modules.driver import (
    _is_page_dialog_open,
    create_driver,
    get_pause_file_path,
    is_bot_paused,
    is_cloudflare_challenge_page,
    set_bot_paused,
    toggle_bot_paused,
)
from bot_modules.kham import (
    KHAM_BUY_BUTTON_SELECTORS,
    KHAM_INSUFFICIENT_SEAT_TEXTS,
    KHAM_SOLD_OUT_TEXTS,
    _kham_captcha_input_empty,
    _kham_extract_seat_number,
    _kham_extract_seat_row,
    _kham_go_back,
    _kham_handle_sold_out_dialog,
    _kham_is_area_row_available,
    _kham_is_computer_seat_page_sold_out,
    _kham_is_page_loaded,
    _kham_is_seat_page_sold_out,
    _kham_longest_consecutive_run,
    _kham_page_has_sold_out_text,
    _kham_parse_available_count,
    _kham_press_add_cart,
    _kham_target_ticket_count,
    _kham_wait_for_captcha_ready,
    _run_kham_captcha_assist,
    kham_add_cart,
    kham_area_select,
    kham_choice_page,
    kham_computer_seat,
    kham_date_select,
    kham_product_detail,
    kham_quantity,
    kham_seat_select,
)
from bot_modules.kktix import (
    KKTIX_AGREEMENT_KEYWORDS,
    KKTIX_NEXT_BUTTON_SELECTORS,
    KKTIX_NEXT_CLICK_COOLDOWN_MS,
    KKTIX_PREFERRED_NEXT_BUTTON_TEXTS,
    _find_clickable_kktix_next_button,
    _is_kktix_next_button_clickable,
    _kktix_checkbox_context_text,
    _kktix_click_agreement_checkbox,
    _kktix_find_ticket_rows,
    _kktix_get_row_quantity_input,
    _kktix_is_agreement_checkbox,
    _kktix_set_ticket_quantity,
    kktix_agree_terms,
    kktix_assign_ticket_number,
    kktix_captcha_text_value,
    kktix_event_redirect,
    kktix_has_human_verification,
    kktix_input_captcha_text,
    kktix_is_login_required,
    kktix_press_next_button,
    kktix_reg_new,
    kktix_registration_form,
)
from bot_modules.other_sites import (
    cityline_area_auto_select,
    cityline_area_selected_text,
    cityline_captcha_auto_focus,
    cityline_event,
    cityline_next_button_press,
    cityline_performance,
    cityline_ticket_number_auto_select,
    facebook_login,
    fami_activity,
    fami_area_auto_select,
    fami_date_auto_select,
    fami_ticket_number_auto_select,
    urbtix_area_auto_select,
    urbtix_next_button_press,
    urbtix_performance,
    urbtix_ticket_number_auto_select,
)
from bot_modules.runtime import register_context
from bot_modules.tixcraft import (
    CONFIRM_TICKET_BUTTON_SELECTORS,
    CONFIRM_TICKET_BUTTON_TEXTS,
    TIXCRAFT_INSUFFICIENT_SEAT_TEXTS,
    TIXCRAFT_SOLD_OUT_TEXTS,
    _click_confirm_button_element,
    _click_tixcraft_game_button,
    _date_diag,
    _describe_button,
    _find_tixcraft_game_buttons,
    _is_tixcraft_game_button,
    _run_captcha_assist,
    TIXCRAFT_AREA_SKIP_COOLDOWN_S,
    _tixcraft_active_area_skips,
    _tixcraft_area_key,
    _tixcraft_area_keyword_matches,
    _tixcraft_area_match_text,
    _tixcraft_area_pick_log,
    _tixcraft_area_skip,
    _tixcraft_area_unavailable_reason,
    _tixcraft_mark_last_area_sold_out,
    _tixcraft_rank_area_candidates,
    _tixcraft_report_area_keyword_miss,
    _tixcraft_area_diag,
    _tixcraft_normalize_area_text,
    _tixcraft_go_back_to_area,
    _tixcraft_snapshot_area_links,
    _tixcraft_is_ticket_page_sold_out,
    _tixcraft_page_has_sold_out_text,
    _tixcraft_parse_area_remaining,
    _tixcraft_parse_sale_datetime,
    TIXCRAFT_MAX_AREA_CLICK_FAILURES_PER_URL,
    TIXCRAFT_MAX_AUTO_CONFIRM_PER_URL,
    TIXCRAFT_MAX_FORM_REFILL_PER_URL,
    _tixcraft_confirm_state,
    _tixcraft_form_needs_refill,
    _tixcraft_find_confirm_button,
    _tixcraft_ready_for_code,
    _tixcraft_scroll_to_confirm_area,
    _tixcraft_maybe_press_confirm,
    _tixcraft_target_ticket_count,
    TIXCRAFT_SALE_REFRESH_DEFAULT_TIERS,
    _tixcraft_configured_sale_time,
    _tixcraft_sale_refresh_due,
    _tixcraft_sale_refresh_interval,
    _tixcraft_sale_wait_should_refresh,
    _tixcraft_sale_wait_state,
    _tixcraft_seat_mode_clicked,
    _tixcraft_verify_code_value,
    area_auto_select,
    date_auto_select,
    ticket_number_auto_fill,
    tixcraft_press_confirm_button,
    tixcraft_redirect,
    tixcraft_select_seat_mode,
    tixcraft_ticket_main,
    tixcraft_verify,
)

logging.basicConfig()
logger = logging.getLogger('logger')

# 執行方式：python chrome_tixcraft.py 或 python3 chrome_tixcraft.py

driver = None


def get_app_root():
    if hasattr(sys, 'frozen'):
        basis = sys.executable
    else:
        basis = os.path.abspath(__file__)
    return os.path.dirname(basis)


app_root = get_app_root()
config_filepath = os.path.join(app_root, 'settings.json')
config_dict = None

homepage = "https://tixcraft.com"
browser = "chrome"
browser_debug_address = ""
ticket_number = "2"
facebook_account = ""

auto_press_next_step_button = False
auto_fill_ticket_number = True
auto_fill_ticket_price = None

date_auto_select_enable = True
date_auto_select_mode = CONST_SELECT_ORDER_DEFAULT
date_keyword = ""

area_auto_select_enable = True
area_auto_select_mode = CONST_SELECT_ORDER_DEFAULT
area_keyword = ""

captcha_assist_enabled = False
captcha_auto_ocr_enabled = False
captcha_prompt_timeout_s = 60
captcha_max_retries = 3
auto_press_confirm_button_enabled = False
tixcraft_auto_press_computer_seat = True
tixcraft_sale_time = ""
tixcraft_sale_wait_refresh_enabled = True
tixcraft_sale_wait_refresh_tiers = TIXCRAFT_SALE_REFRESH_DEFAULT_TIERS

kktix_area_auto_select_mode = CONST_SELECT_ORDER_DEFAULT
kktix_area_keyword = ""
kktix_area_exclude_keyword = ""

kktix_answer_dictionary = ""
kktix_answer_dictionary_list = None

kham_date_auto_select_enable = True
kham_date_auto_select_mode = CONST_SELECT_ORDER_DEFAULT
kham_date_keyword = ""

kham_area_auto_select_enable = True
kham_area_auto_select_mode = CONST_SELECT_ORDER_DEFAULT
kham_area_keyword = ""

kham_auto_select_seat = True
kham_auto_press_add_cart = True
kham_auto_press_computer_seat = True

# Register this module as the shared runtime context for bot_modules/*.
register_context(sys.modules[__name__])

_CONFIG_KEYS = (
    "config_filepath",
    "config_dict",
    "homepage",
    "browser",
    "browser_debug_address",
    "ticket_number",
    "facebook_account",
    "auto_press_next_step_button",
    "auto_fill_ticket_number",
    "date_auto_select_enable",
    "date_auto_select_mode",
    "date_keyword",
    "area_auto_select_enable",
    "area_auto_select_mode",
    "area_keyword",
    "captcha_assist_enabled",
    "captcha_auto_ocr_enabled",
    "captcha_prompt_timeout_s",
    "captcha_max_retries",
    "auto_press_confirm_button_enabled",
    "tixcraft_auto_press_computer_seat",
    "tixcraft_sale_time",
    "tixcraft_sale_wait_refresh_enabled",
    "tixcraft_sale_wait_refresh_tiers",
    "kktix_area_auto_select_mode",
    "kktix_area_keyword",
    "kktix_area_exclude_keyword",
    "kktix_answer_dictionary",
    "kktix_answer_dictionary_list",
    "kham_date_auto_select_enable",
    "kham_date_auto_select_mode",
    "kham_date_keyword",
    "kham_area_auto_select_enable",
    "kham_area_auto_select_mode",
    "kham_area_keyword",
    "kham_auto_select_seat",
    "kham_auto_press_add_cart",
    "kham_auto_press_computer_seat",
)


def load_config(filepath=None):
    mod_globals = globals()
    current_values = {k: mod_globals[k] for k in _CONFIG_KEYS}
    loaded, updated = parse_config(filepath, get_app_root(), current_values)
    for key, val in updated.items():
        mod_globals[key] = val
    return loaded


_DEFAULT_CLOSE_ALERT_TEXT = (
    u"尚未啟售",
    u"尚未開放",
    u"尚未開賣",
    u"目前未開放",
)


_UNMATCHED_ALERT_LOG = {"text": None, "next_log": 0.0}
_UNMATCHED_ALERT_LOG_INTERVAL_S = 30.0


def _log_unmatched_alert(text):
    """Report an alert the bot does not know how to close.

    Only a human can decide whether such an alert should be accepted or
    dismissed, so it is left open and the main loop keeps waiting. Without
    this message the bot would spin silently on a blocking dialog.
    """
    now = time.time()
    if _UNMATCHED_ALERT_LOG["text"] != text or now >= _UNMATCHED_ALERT_LOG["next_log"]:
        print("unhandled alert, waiting for manual action: %s" % text)
        _UNMATCHED_ALERT_LOG["text"] = text
        _UNMATCHED_ALERT_LOG["next_log"] = now + _UNMATCHED_ALERT_LOG_INTERVAL_S


def _handle_native_alert(last_url):
    """Handle any open browser alert. Returns (should_continue, should_quit).

    ``should_continue`` is True whenever an alert is open: either the bot closed
    a known one, or it is an unrecognised alert that is deliberately left open
    for the user. It is never True for an alert that was silently ignored.
    """
    try:
        alert = driver.switch_to.alert if driver is not None else None
        if alert is None:
            return False, False

        alert_text = alert.text
        if alert_text is None:
            return False, False

        is_match_auto_close = any(txt in alert_text for txt in _DEFAULT_CLOSE_ALERT_TEXT)
        is_kham_sold_out_alert = (
            'kham.com.tw' in last_url
            and any(txt in alert_text for txt in (KHAM_SOLD_OUT_TEXTS + KHAM_INSUFFICIENT_SEAT_TEXTS))
        )
        alert_lower = alert_text.lower()
        is_tixcraft_sold_out_alert = (
            'tixcraft.com' in last_url
            and any(txt in alert_lower for txt in (TIXCRAFT_SOLD_OUT_TEXTS + TIXCRAFT_INSUFFICIENT_SEAT_TEXTS))
        )
        if is_match_auto_close or is_kham_sold_out_alert or is_tixcraft_sold_out_alert:
            alert.accept()
            print("alert3 accepted")
            _UNMATCHED_ALERT_LOG["text"] = None
            if is_kham_sold_out_alert and (
                'UTK0205_.aspx' in last_url or 'UTK0201_001.aspx' in last_url
            ):
                _kham_go_back()
            elif is_tixcraft_sold_out_alert and '/ticket/ticket/' in last_url:
                _tixcraft_go_back_to_area(last_url)
            else:
                time.sleep(0.5)
            return True, False

        _log_unmatched_alert(alert_text)
        return True, False
    except NoAlertPresentException:
        _UNMATCHED_ALERT_LOG["text"] = None
        return False, False
    except NoSuchWindowException:
        try:
            window_handles = driver.window_handles
            if len(window_handles) >= 1:
                driver.switch_to.window(window_handles[0])
                return False, False
        except Exception:
            pass
        print(u'quit bot')
        return False, True
    except Exception as exc:
        if _is_driver_closed_error(exc):
            print(u'quit bot')
            return False, True
        logger.error('Exception2 for alert')
        logger.error(exc, exc_info=True)
    return False, False


# Once tixcraft shows the order or payment page the ticket is secured and the
# rest belongs to the user, so the bot pauses itself there. It is the normal
# pause: resuming it brings the bot back, and the same page is never paused
# twice, so resuming while still on the order page does not undo the resume.
_TIXCRAFT_HANDOVER_URL_MARKERS = ('/ticket/order', '/ticket/payment')

_tixcraft_auto_paused = {"url": None}


def _tixcraft_is_handover_url(url):
    return any(marker in url for marker in _TIXCRAFT_HANDOVER_URL_MARKERS)


def _tixcraft_auto_pause_on_handover(url):
    """Pause the bot the first time it sees a given order/payment page."""
    state = _tixcraft_auto_paused
    if state["url"] == url:
        return False
    state["url"] = url
    print(
        "Tixcraft: ticket secured (%s). The bot is paused; "
        "order details and payment are yours to finish." % url
    )
    set_bot_paused(True)
    return True


def _dispatch_site_url(url, is_verifyCode_editing, answer_index):
    """Route the current URL to the appropriate ticketing site handler."""
    if 'tixcraft.com' in url:
        if _tixcraft_is_handover_url(url):
            return is_verifyCode_editing, answer_index
        if tixcraft_redirect(url):
            return is_verifyCode_editing, answer_index
        tixcraft_select_seat_mode(url)
        if date_auto_select_enable:
            date_auto_select(url)
        if area_auto_select_enable:
            area_auto_select(url)
        if '/ticket/verify/' in url:
            tixcraft_verify(url)
        if '/ticket/ticket/' in url:
            is_verifyCode_editing = tixcraft_ticket_main(url, is_verifyCode_editing)
        else:
            is_verifyCode_editing = False

    if 'kktix.c' in url:
        if '/registrations/new' in url:
            answer_index = kktix_reg_new(url, answer_index)
        elif '/registrations/' in url:
            answer_index = kktix_registration_form(url, answer_index)
        else:
            answer_index = -1
            if '/events/' in url and '/registrations' not in url:
                kktix_event_redirect(url)

    if 'famiticket.com' in url and 'activity_info.aspx' in url:
        fami_activity(url)

    if 'urbtix.hk' in url:
        if 'msg.urbtix.hk' in url or 'busy.urbtix.hk' in url:
            time.sleep(1.1)
            driver.get('http://www.urbtix.hk/')
        if '/performanceDetail/' in url:
            urbtix_performance(url)

    if 'cityline.com' in url:
        if '/event.do' in url:
            cityline_event(url)
        if '/Events.do' in url and len(driver.window_handles) == 2:
            try:
                driver.close()
            except Exception:
                pass
        if '/performance.do' in url:
            cityline_performance(url)

    if 'kham.com.tw' in url:
        if 'UTK0201_000.aspx' in url:
            kham_choice_page(url)
        elif 'UTK0201_001.aspx' in url:
            kham_computer_seat(url)
        elif 'UTK0201_00.aspx' in url:
            if kham_date_auto_select_enable:
                kham_date_select(url)
        elif 'UTK0201_.aspx' in url:
            kham_product_detail(url)
        elif 'UTK0204_.aspx' in url:
            if kham_area_auto_select_enable:
                kham_area_select(url)
        elif 'UTK0205_.aspx' in url:
            if _kham_is_seat_page_sold_out():
                _kham_go_back()
                return is_verifyCode_editing, answer_index
            kham_quantity(url)
            kham_seat_select(url)
            kham_add_cart(url)

    return is_verifyCode_editing, answer_index


def main():
    global driver

    if load_config() is None:
        sys.exit(1)

    try:
        driver = create_driver(browser)
        if browser_debug_address:
            print("Attached to existing browser at %s" % browser_debug_address)
            open_homepage = True
            try:
                if not _is_blank_page(driver.current_url):
                    open_homepage = False
            except Exception:
                pass
            if open_homepage:
                driver.get(homepage)
        else:
            driver.get(homepage)
    except Exception as exc:
        logger.error("Failed to initialize WebDriver: %s", exc, exc_info=True)
        if (getattr(sys, "frozen", False) or "__compiled__" in globals()) and sys.stdin and sys.stdin.isatty():
            try:
                input("\nPress Enter to close...")
            except EOFError:
                pass
        sys.exit(1)

    if captcha_auto_ocr_enabled:
        try:
            if warm_up_ocr():
                print("CAPTCHA OCR engine warmed up")
            else:
                print("CAPTCHA OCR engine unavailable; automatic recognition is off")
        except Exception as exc:
            print("CAPTCHA OCR warm-up failed: %s" % exc)

    last_url = ""
    is_verifyCode_editing = False
    answer_index = -1
    was_paused = False
    was_cf_paused = False

    try:
        while True:
            time.sleep(0.1)

            if is_bot_paused():
                if not was_paused:
                    print("Bot paused (manual control). Click Resume to continue.")
                    was_paused = True
                time.sleep(0.2)
                continue
            elif was_paused:
                print("Bot resumed.")
                was_paused = False

            alert_handled, should_quit = _handle_native_alert(last_url)
            if should_quit:
                break
            if alert_handled:
                continue

            url = ""
            try:
                url = driver.current_url
            except NoSuchWindowException:
                try:
                    window_handles = driver.window_handles
                    if len(window_handles) >= 1:
                        driver.switch_to.window(window_handles[0])
                    else:
                        print(u'quit bot')
                        break
                except Exception:
                    print(u'quit bot')
                    break
            except UnexpectedAlertPresentException:
                if last_url == "" or (u'tixcraft' in last_url and u'/verify/' in last_url):
                    try:
                        driver.switch_to.alert.accept()
                    except NoAlertPresentException:
                        pass
            except Exception as exc:
                if _is_driver_closed_error(exc):
                    print(u'quit bot')
                    break
                logger.error(exc, exc_info=True)

            if not url:
                continue

            if url != last_url:
                print(url)
            last_url = url

            if 'tixcraft.com' in url and _tixcraft_is_handover_url(url):
                _tixcraft_auto_pause_on_handover(url)
                continue

            if is_cloudflare_challenge_page(url):
                if not was_cf_paused:
                    print("Cloudflare verification detected; pausing automation for manual completion...")
                    was_cf_paused = True
                time.sleep(0.5)
                continue
            elif was_cf_paused:
                print("Cloudflare verification cleared; resuming automation.")
                was_cf_paused = False

            if 'kham.com.tw' in url and _kham_handle_sold_out_dialog(url):
                time.sleep(0.2)
                continue
            if _is_page_dialog_open():
                time.sleep(0.3)
                continue

            is_verifyCode_editing, answer_index = _dispatch_site_url(
                url, is_verifyCode_editing, answer_index
            )
    except KeyboardInterrupt:
        print("Stopped by user.")
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


if __name__ == "__main__":
    main()