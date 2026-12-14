"""KKTIX automation flows."""

import time
from urllib.parse import urlparse

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from bot_modules.common import (
    _kktix_parse_positive_int,
    _normalize_kktix_match_text,
    _parse_keywords,
    _select_target_index,
)
from bot_modules.runtime import get_context
from bot_modules.tixcraft import _date_diag

KKTIX_AGREEMENT_KEYWORDS = (
    'agree', 'accept', 'terms', 'privacy', 'policy',
    '同意', '條款', '隱私', '政策',
)

KKTIX_NEXT_BUTTON_SELECTORS = (
    '#registrationsNewApp div.form-actions button.btn-primary',
    'div.form-actions button.btn-primary',
    'button.btn-primary[ng-click*="challenge"]',
    'button[type="submit"].btn-primary',
)
# Seated events (e.g. concerts) show "自行選位" (pick your own seat) and
# "電腦配位" (let the system assign seats) instead of a plain "下一步".
# Prefer "電腦配位" because it is the fastest fully-automatic path (no seat map).
KKTIX_PREFERRED_NEXT_BUTTON_TEXTS = (
    '電腦配位',
    '下一步',
    '確認',
)
KKTIX_NEXT_CLICK_COOLDOWN_MS = 1500


def kktix_event_redirect(url):
    ctx = get_context()
    parsed = urlparse(url)
    path = parsed.path or ""
    if "/events/" not in path or "/registrations" in path:
        return False

    selectors = (
        'a.btn-point[href*="/registrations/new"]',
        'a[href*="/registrations/new"]',
        'a.btn-point[href*="registrations"]',
    )
    for selector in selectors:
        try:
            links = ctx.driver.find_elements(By.CSS_SELECTOR, selector)
            for link in links:
                if not link.is_displayed() or not link.is_enabled():
                    continue
                href = link.get_attribute("href")
                if not href:
                    continue
                # Use driver.get() instead of link.click(): the click is async and
                # the bot may check the ticket list before the registrations page has
                # finished loading, which made it wrongly report "no available".
                try:
                    ctx.driver.get(href)
                    return True
                except Exception as exc:
                    print("navigate kktix registrations fail:", exc)
        except Exception:
            pass
    return False


def _kktix_get_row_quantity_input(row):
    selectors = (
        '.ticket-quantity input[type="text"], .ticket-quantity input[type="number"], .ticket-quantity input:not([type])',
        'input[type="text"], input[type="number"], input:not([type])',
    )
    for selector in selectors:
        try:
            inputs = row.find_elements(By.CSS_SELECTOR, selector)
            for inp in inputs:
                inp_type = (inp.get_attribute("type") or "text").strip().lower()
                if inp_type in ("hidden", "checkbox", "radio", "submit", "button"):
                    continue
                if not inp.is_displayed() or not inp.is_enabled():
                    continue
                if inp.get_attribute("disabled") is not None:
                    continue
                return inp
        except Exception:
            pass
    return None


def _kktix_find_ticket_rows():
    ctx = get_context()
    rows = []
    for selector in ('.ticket-unit', '.display-table-row'):
        try:
            found = ctx.driver.find_elements(By.CSS_SELECTOR, selector)
            if found:
                rows = found
                break
        except Exception:
            pass

    available = []
    for row in rows:
        try:
            if not row.is_displayed() or not row.is_enabled():
                continue
        except Exception:
            continue

        qty_input = _kktix_get_row_quantity_input(row)
        if qty_input is None:
            continue

        available.append((row, qty_input))
    return available


def _kktix_set_ticket_quantity(row, qty_input, target_qty):
    ctx = get_context()
    current_val = _kktix_parse_positive_int(qty_input.get_attribute('value'))
    if current_val > 0:
        return True

    target_int = _kktix_parse_positive_int(target_qty)
    if target_int <= 0:
        target_int = 1

    candidates = [str(target_int)]
    if target_int != 1:
        candidates.append("1")

    for qty_str in candidates:
        desired = int(qty_str)
        # Strategy A: direct input + input/change events so AngularJS ng-model updates.
        try:
            if qty_input.get_attribute('readonly') is None:
                qty_input.clear()
                qty_input.send_keys(qty_str)
                ctx.driver.execute_script(
                    "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
                    "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                    qty_input,
                )
                actual = _kktix_parse_positive_int(qty_input.get_attribute('value'))
                if actual == desired:
                    return True
                ctx.driver.execute_script(
                    "arguments[0].value = arguments[1];"
                    "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
                    "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                    qty_input,
                    qty_str,
                )
                if _kktix_parse_positive_int(qty_input.get_attribute('value')) == desired:
                    return True
        except Exception as exc:
            print("assign ticket number via input fail:", exc)

        # Strategy B: click plus button if direct typing is unavailable or did not update the value.
        try:
            plus_buttons = row.find_elements(By.CSS_SELECTOR, 'button.plus, .btn-default.plus, .plus')
            plus_btn = next(
                (
                    b for b in plus_buttons
                    if b.is_displayed() and b.is_enabled() and b.get_attribute('disabled') is None
                ),
                None,
            )
            if plus_btn is not None:
                for _ in range(desired):
                    if _kktix_parse_positive_int(qty_input.get_attribute('value')) >= desired:
                        break
                    if not plus_btn.is_enabled() or plus_btn.get_attribute('disabled') is not None:
                        break
                    plus_btn.click()
                if _kktix_parse_positive_int(qty_input.get_attribute('value')) > 0:
                    return True
        except Exception:
            pass

    return False


def _kktix_checkbox_context_text(checkbox):
    texts = []
    try:
        texts.append(checkbox.text or "")
    except Exception:
        pass
    try:
        label = checkbox.find_element(By.XPATH, 'ancestor::label[1]')
        if label is not None:
            texts.append(label.text or "")
    except Exception:
        pass
    try:
        parent = checkbox.find_element(By.XPATH, '..')
        if parent is not None:
            texts.append(parent.text or "")
    except Exception:
        pass
    return " ".join(texts)


def _kktix_is_agreement_checkbox(checkbox):
    try:
        if not checkbox.is_displayed():
            return False
    except Exception:
        return False

    text = _kktix_checkbox_context_text(checkbox)
    normalized = text.casefold()
    return any(keyword.casefold() in normalized for keyword in KKTIX_AGREEMENT_KEYWORDS)


def _kktix_click_agreement_checkbox(checkbox):
    ctx = get_context()
    if checkbox is None:
        return False

    try:
        if not checkbox.is_selected():
            checkbox.click()
    except Exception as exc:
        print("click agreement checkbox fail:", exc)

    try:
        if not checkbox.is_selected():
            ctx.driver.execute_script(
                "arguments[0].checked = true;"
                "arguments[0].dispatchEvent(new Event('click', {bubbles: true}));"
                "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                checkbox,
            )
        return checkbox.is_selected()
    except Exception as exc:
        print("javascript check agreement checkbox fail:", exc)
        return False


def kktix_agree_terms():
    ctx = get_context()
    try:
        checkbox = ctx.driver.find_element(By.ID, 'person_agree_terms')
        _kktix_click_agreement_checkbox(checkbox)
    except Exception:
        pass

    try:
        controls = ctx.driver.find_elements(By.CSS_SELECTOR, 'input[type="checkbox"], input[type="radio"]')
        for control in controls:
            if _kktix_is_agreement_checkbox(control):
                _kktix_click_agreement_checkbox(control)
    except Exception as exc:
        print("find agreement checkboxes fail:", exc)

    return True


def kktix_registration_form(url, answer_index):
    """Handle the KKTIX step-2 page (fill registration info / confirm order)."""
    ctx = get_context()
    ctx.kktix_agree_terms()

    has_verification, custom_input = ctx.kktix_has_human_verification()
    if has_verification:
        captcha_done = False
        if custom_input is not None:
            try:
                captcha_done = len(custom_input.get_attribute('value') or "") > 0
                if not captcha_done:
                    already_focused = custom_input.get_attribute('data-bot-focused') == '1'
                    if not already_focused:
                        ctx.driver.execute_script(
                            "arguments[0].setAttribute('data-bot-focused', '1'); arguments[0].focus();",
                            custom_input,
                        )
            except Exception:
                pass
        if not captcha_done:
            return answer_index

    if ctx.auto_press_next_step_button:
        ctx.kktix_press_next_button()

    return answer_index


def kktix_is_login_required(app_div=None):
    ctx = get_context()
    scope = app_div
    if scope is None:
        try:
            scope = ctx.driver.find_element(By.ID, 'registrationsNewApp')
        except Exception:
            return False

    try:
        sign_in_links = scope.find_elements(
            By.CSS_SELECTOR,
            'a[href*="/users/sign_in"], a[href*="sign_in"], button[ng-click*="signIn"], button[ng-click*="login"]',
        )
        for el in sign_in_links:
            if el.is_displayed():
                return True
    except Exception:
        pass

    return False


def kktix_has_human_verification():
    ctx = get_context()
    custom_input = None
    try:
        captcha_divs = ctx.driver.find_elements(By.CSS_SELECTOR, '.custom-captcha-inner')
        for div in captcha_divs:
            if div.is_displayed():
                try:
                    custom_input = div.find_element(By.TAG_NAME, 'input')
                except Exception:
                    custom_input = None
                return True, custom_input
    except Exception:
        pass

    widget_selectors = (
        '.g-recaptcha',
        'iframe[src*="recaptcha"]',
        '.h-captcha',
        'iframe[src*="hcaptcha"]',
        'iframe[src*="turnstile"]',
        'input[name="cf-turnstile-response"]',
    )
    for selector in widget_selectors:
        try:
            elements = ctx.driver.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                if el.is_displayed():
                    return True, None
        except Exception:
            pass

    return False, None


def _is_kktix_next_button_clickable(btn):
    try:
        if not btn.is_displayed() or not btn.is_enabled():
            return False
        if btn.get_attribute('disabled') is not None:
            return False
        cls = (btn.get_attribute('class') or '').split()
        if 'disabled' in cls or 'ng-hide' in cls:
            return False
        return True
    except Exception:
        return False


def _find_clickable_kktix_next_button(drv=None):
    ctx = get_context()
    target_driver = drv or ctx.driver

    for text in KKTIX_PREFERRED_NEXT_BUTTON_TEXTS:
        try:
            buttons = target_driver.find_elements(By.CSS_SELECTOR, 'button, a.btn, a.btn-primary')
            for btn in buttons:
                try:
                    btn_text = (btn.text or '').strip()
                except Exception:
                    continue
                if text in btn_text and _is_kktix_next_button_clickable(btn):
                    return btn
        except Exception:
            pass

    for selector in KKTIX_NEXT_BUTTON_SELECTORS:
        try:
            buttons = target_driver.find_elements(By.CSS_SELECTOR, selector)
            for btn in buttons:
                if _is_kktix_next_button_clickable(btn):
                    return btn
        except Exception:
            pass
    return False


def kktix_press_next_button():
    ctx = get_context()
    try:
        within_cooldown = ctx.driver.execute_script(
            "var last = window.__kktix_next_clicked_at || 0;"
            "return last > 0 && (Date.now() - last) < arguments[0];",
            KKTIX_NEXT_CLICK_COOLDOWN_MS,
        )
        if within_cooldown:
            return False
    except Exception:
        pass

    next_step_button = None
    try:
        wait = WebDriverWait(ctx.driver, 0.8, poll_frequency=0.05)
        next_step_button = wait.until(_find_clickable_kktix_next_button)
    except Exception:
        next_step_button = _find_clickable_kktix_next_button(ctx.driver) or None

    if not next_step_button:
        return False

    try:
        ctx.driver.execute_script("window.__kktix_next_clicked_at = Date.now();")
    except Exception:
        pass

    try:
        next_step_button.click()
        return True
    except Exception:
        try:
            ctx.driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();",
                next_step_button,
            )
            return True
        except Exception:
            try:
                ctx.driver.execute_script("window.__kktix_next_clicked_at = 0;")
            except Exception:
                pass
            return False


def kktix_captcha_text_value(captcha_inner_div):
    ret = ""
    if captcha_inner_div is not None:
        try:
            captcha_password_text = captcha_inner_div.find_element(By.TAG_NAME, "input")
            if captcha_password_text is not None:
                ret = captcha_password_text.get_attribute('value') or ""
            else:
                print("find captcha input field fail")
        except Exception:
            print("find captcha_inner_div Exception:")
    return ret


def kktix_input_captcha_text(captcha_inner_div, captcha_password_string, force_overwrite=False):
    ret = False
    try:
        if captcha_inner_div is not None and captcha_password_string is not None:
            captcha_password_text = captcha_inner_div.find_element(By.TAG_NAME, "input")
            if captcha_password_text is not None:
                inputed_captcha_text = captcha_password_text.get_attribute('value') or ""
                if force_overwrite or len(inputed_captcha_text) == 0:
                    if force_overwrite:
                        captcha_password_text.clear()
                    captcha_password_text.send_keys(captcha_password_string)
                    print("send captcha keys:" + captcha_password_string)
                    ret = True
            else:
                print("find captcha input field fail")
    except Exception:
        print("find kktix_input_captcha_text Exception:")
    return ret


def kktix_assign_ticket_number():
    ctx = get_context()
    available_rows = _kktix_find_ticket_rows()
    if not available_rows:
        return False

    for _, qty_input in available_rows:
        try:
            if _kktix_parse_positive_int(qty_input.get_attribute('value')) > 0:
                return True
        except Exception:
            pass

    exclude_keywords = [_normalize_kktix_match_text(kw) for kw in _parse_keywords(ctx.kktix_area_exclude_keyword)]
    include_keywords = [_normalize_kktix_match_text(kw) for kw in _parse_keywords(ctx.kktix_area_keyword)]

    filtered_rows = []
    for row, qty_input in available_rows:
        try:
            row_text = row.text or ""
        except Exception:
            continue

        norm_row_text = _normalize_kktix_match_text(row_text)
        if any(ex_kw in norm_row_text for ex_kw in exclude_keywords):
            continue
        filtered_rows.append((row, qty_input, norm_row_text))

    if not filtered_rows:
        return False

    candidates = []
    if not include_keywords:
        candidates = [(row, qty_input) for row, qty_input, _ in filtered_rows]
    else:
        for kw in include_keywords:
            tier = [(row, qty_input) for row, qty_input, norm_row_text in filtered_rows if kw in norm_row_text]
            if tier:
                candidates = tier
                break

    if not candidates:
        return False

    target_row_index = _select_target_index(len(candidates), ctx.kktix_area_auto_select_mode)
    if target_row_index < 0:
        return False

    target_row, target_input = candidates[target_row_index]
    return _kktix_set_ticket_quantity(target_row, target_input, ctx.ticket_number)


def kktix_reg_new(url, answer_index):
    ctx = get_context()
    available_rows = _kktix_find_ticket_rows()
    if not available_rows:
        try:
            WebDriverWait(ctx.driver, 3, poll_frequency=0.2).until(
                lambda drv: len(_kktix_find_ticket_rows()) > 0
            )
            available_rows = _kktix_find_ticket_rows()
        except TimeoutException:
            available_rows = []

    if not available_rows:
        try:
            app_div = ctx.driver.find_element(By.ID, 'registrationsNewApp')
            if app_div is not None and kktix_is_login_required(app_div):
                _date_diag("KKTIX requires login on /registrations/new; pausing auto-refresh for manual sign-in.")
                return answer_index
        except Exception:
            pass

        print("no available KKTIX ticket inputs yet, refreshing...")
        try:
            time.sleep(0.5)
            ctx.driver.refresh()
        except Exception:
            pass
        return -1

    kktix_agree_terms()

    is_assign_ticket_number = False
    if ctx.auto_fill_ticket_number:
        for _ in range(3):
            is_assign_ticket_number = kktix_assign_ticket_number()
            if is_assign_ticket_number:
                break
            time.sleep(0.1)

        has_area_filter = (
            len(_parse_keywords(ctx.kktix_area_keyword)) > 0
            or len(_parse_keywords(ctx.kktix_area_exclude_keyword)) > 0
        )
        if not is_assign_ticket_number and has_area_filter:
            print("(with area filter) no matching KKTIX ticket available, refreshing...")
            try:
                time.sleep(0.3)
                ctx.driver.refresh()
            except Exception:
                pass
            return -1
    else:
        for _, qty_input in available_rows:
            try:
                if _kktix_parse_positive_int(qty_input.get_attribute('value')) > 0:
                    is_assign_ticket_number = True
                    break
            except Exception:
                pass

    has_verification, custom_input = kktix_has_human_verification()
    if has_verification:
        if custom_input is not None:
            try:
                current_val = custom_input.get_attribute('value') or ""
                already_focused = custom_input.get_attribute('data-bot-focused') == '1'
                if len(current_val) == 0 and not already_focused:
                    ctx.driver.execute_script(
                        "arguments[0].setAttribute('data-bot-focused', '1'); arguments[0].focus();",
                        custom_input,
                    )
            except Exception:
                pass
        return answer_index

    if ctx.auto_press_next_step_button and is_assign_ticket_number:
        kktix_press_next_button()

    return answer_index
