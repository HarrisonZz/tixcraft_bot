"""KHAM (寬宏售票 / utiki platform) automation flows."""

import re
import time

from selenium.webdriver.common.by import By

from captcha_assist import (
    KHAM_CAPTCHA_IMAGE_SELECTORS,
    KHAM_VERIFY_CODE_SELECTOR,
)

from bot_modules.common import (
    _select_target_index,
    click_matching_control,
    is_page_loaded,
    navigate_back_and_refresh,
    page_has_any_text,
    parse_target_ticket_count,
)
from bot_modules.runtime import get_context

# KHAM uses the "utiki" ticketing platform (ASP.NET WebForms). The buy flow is:
#   1. product detail : UTK0201_.aspx?PRODUCT_ID=...   -> click 我要購票 / 立即購票
#   2. date/場次 select: UTK0201_00.aspx?PRODUCT_ID=... -> click 立即訂購 button
#   3. area/票區 select: UTK0204_.aspx / UTK0201_000.aspx
#      (#salesTable tr.status_tr rows; skip sold-out, click row)
#   4. quantity/seat  : UTK0205_.aspx (自行選位) or UTK0201_001.aspx (電腦配位)
KHAM_BUY_BUTTON_SELECTORS = ("#GO_BUY2", "#GO_BUY")
KHAM_SOLD_OUT_TEXTS = (
    "已售完",
    "售完",
    "完售",
    "已售罄",
    "售罄",
    "已額滿",
    "額滿",
    "無空位",
    "已無空位",
    "暫無空位",
    "尚無空位",
    "無座位",
    "已無座位",
    "無可用座位",
    "目前無座位",
    "目前無可售座位",
    "無可售票券",
    "暫無可售票券",
    "暫無票券",
    "票券已售完",
    "無票",
    "已無票",
)
KHAM_INSUFFICIENT_SEAT_TEXTS = (
    "座位不足",
    "剩餘座位不足",
    "票券不足",
    "票券數量不足",
    "張數不足",
    "剩餘張數不足",
    "可售張數不足",
)
KHAM_SOLD_OUT_ROW_CLASSES = ("soldout", "sold-out", "sold_out", "disabled")
KHAM_BACK_BUTTON_TEXTS = (
    "重新選擇票區",
    "重選票區",
    "回票區",
    "返回票區",
    "選擇其他票區",
    "回上一頁",
    "返回上一頁",
    "上一頁",
)


def _kham_wait_for_captcha_ready(driver_instance, timeout_s=8):
    # The KHAM captcha image (#chk_pic) starts as a 1x1 data-URL placeholder and
    # is replaced asynchronously by the jquery.captcha plugin. Wait until its src
    # no longer points to a data: URL so capture_captcha_image reads a real image.
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            img = driver_instance.find_element(By.CSS_SELECTOR, "#chk_pic")
            src = (img.get_attribute("src") or "").strip()
            if src and "data:" not in src:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _kham_captcha_input_empty(driver_instance):
    # Return True only when the KHAM verification input exists and is empty, so
    # the 0.1s main loop does not repeatedly clobber a value the user is typing.
    try:
        el = driver_instance.find_element(By.CSS_SELECTOR, KHAM_VERIFY_CODE_SELECTOR)
        return not (el.get_attribute("value") or "").strip()
    except Exception:
        return False


def _run_kham_captcha_assist(driver_instance):
    ctx = get_context()
    if not (ctx.captcha_assist_enabled or ctx.captcha_auto_ocr_enabled):
        return None

    try:
        _kham_wait_for_captcha_ready(driver_instance)
        assist = ctx.CaptchaAssist(
            timeout_s=ctx.captcha_prompt_timeout_s,
            max_retries=ctx.captcha_max_retries,
            auto_ocr=ctx.captcha_auto_ocr_enabled,
            prompt_enabled=ctx.captcha_assist_enabled,
            image_selectors=KHAM_CAPTCHA_IMAGE_SELECTORS,
            input_selector=KHAM_VERIFY_CODE_SELECTOR,
        )
        return assist.run(driver_instance)
    except Exception as exc:
        print("KHAM CAPTCHA assist failed: %s" % exc)
        return None


def _kham_target_ticket_count():
    return parse_target_ticket_count(get_context().ticket_number)


def _kham_parse_available_count(avail_text):
    # Parse the 空位 / 剩餘 cell text on KHAM area rows.
    # Returns:
    #   0         -> explicitly sold out / zero seats
    #   int (> 0) -> explicit remaining seat count
    #   None      -> non-numeric available status (e.g. "熱賣中") or empty
    text = (avail_text or "").strip()
    if not text:
        return None
    if any(txt in text for txt in KHAM_SOLD_OUT_TEXTS):
        return 0
    if text in ("-", "--", "－", "—", "無", "滿", "X", "x", "×"):
        return 0
    m = re.fullmatch(r'(?:剩餘?|餘|尚餘|僅剩)?\s*(\d+)\s*(?:張|位|席|個)?', text)
    if m:
        return int(m.group(1))
    return None


def _kham_is_area_row_available(row, required_tickets=1):
    # Determine whether a #salesTable tr.status_tr row has enough seats left.
    try:
        if not row.is_displayed():
            return False
    except Exception:
        pass

    cls = ""
    try:
        cls = (row.get_attribute("class") or "").lower()
    except Exception:
        pass
    if any(marker in cls for marker in KHAM_SOLD_OUT_ROW_CLASSES):
        return False

    avail = ""
    avail_cell = None
    try:
        avail_cells = row.find_elements(By.CSS_SELECTOR, 'td[data-title^="空位"], td[data-title^="剩餘"]')
        if avail_cells:
            avail_cell = avail_cells[0]
            avail = avail_cell.text.strip()
        else:
            tds = row.find_elements(By.TAG_NAME, "td")
            if len(tds) >= 2:
                avail_cell = tds[-1]
                avail = avail_cell.text.strip()
    except Exception:
        pass

    if avail_cell is not None:
        try:
            cell_cls = (avail_cell.get_attribute("class") or "").lower()
            if any(marker in cell_cls for marker in KHAM_SOLD_OUT_ROW_CLASSES):
                return False
        except Exception:
            pass

    count = _kham_parse_available_count(avail)
    if count is not None:
        if count <= 0 or count < required_tickets:
            return False
    return True


def _kham_page_has_sold_out_text():
    return page_has_any_text(
        get_context().driver,
        KHAM_SOLD_OUT_TEXTS + KHAM_INSUFFICIENT_SEAT_TEXTS,
    )


def _kham_is_page_loaded():
    return is_page_loaded(get_context().driver)


def _kham_go_back():
    ctx = get_context()
    clicked_label = click_matching_control(ctx.driver, KHAM_BACK_BUTTON_TEXTS)
    if clicked_label is not None:
        print("KHAM: no seats/tickets available, clicked '%s' to go back" % clicked_label)
        return True

    return navigate_back_and_refresh(
        ctx.driver,
        refresh_url_markers=("UTK0204_.aspx", "UTK0201_000.aspx"),
        log_prefix="KHAM: no seats/tickets available,",
    )


def _kham_is_seat_page_sold_out():
    ctx = get_context()
    try:
        count_el = ctx.driver.find_element(By.CSS_SELECTOR, "#SELECT_COUNT")
        if int((count_el.text or "0").strip() or 0) > 0:
            return False
    except Exception:
        pass

    try:
        if ctx.driver.find_elements(By.CSS_SELECTOR, "#TBL td.empty"):
            return False
    except Exception:
        return False

    try:
        if ctx.driver.find_elements(By.CSS_SELECTOR, "#TBL td"):
            return True
    except Exception:
        pass

    if _kham_is_page_loaded() and _kham_page_has_sold_out_text():
        return True

    return False


def _kham_is_computer_seat_page_sold_out():
    ctx = get_context()
    amount = None
    try:
        amount = ctx.driver.find_element(By.CSS_SELECTOR, "#AMOUNT")
    except Exception:
        amount = None

    if amount is not None:
        try:
            if not amount.is_displayed() or not amount.is_enabled():
                return True
        except Exception:
            pass

        tag = ""
        try:
            tag = (amount.tag_name or "").lower()
        except Exception:
            pass

        if tag == "select":
            try:
                options = amount.find_elements(By.TAG_NAME, "option")
                has_positive = False
                for opt in options:
                    val = (opt.get_attribute("value") or opt.text or "").strip()
                    try:
                        if int(val) > 0:
                            has_positive = True
                            break
                    except ValueError:
                        continue
                if len(options) > 0 and not has_positive:
                    return True
            except Exception:
                pass
        else:
            try:
                max_attr = (amount.get_attribute("max") or "").strip()
                if max_attr and int(max_attr) <= 0:
                    return True
            except (TypeError, ValueError):
                pass

        if _kham_page_has_sold_out_text():
            add_btn_ready = False
            for selector in ("#addcart button", "#addcart"):
                try:
                    btn = ctx.driver.find_element(By.CSS_SELECTOR, selector)
                    if btn is not None and btn.is_displayed() and btn.is_enabled():
                        add_btn_ready = True
                        break
                except Exception:
                    continue
            if not add_btn_ready:
                return True
        return False

    if _kham_is_page_loaded() and _kham_page_has_sold_out_text():
        return True
    return False


def kham_product_detail(url):
    ctx = get_context()
    ret = False
    for selector in KHAM_BUY_BUTTON_SELECTORS:
        try:
            btn = ctx.driver.find_element(By.CSS_SELECTOR, selector)
            if btn is None:
                continue
            if btn.is_enabled():
                btn.click()
                ret = True
            break
        except Exception:
            continue
    return ret


def kham_date_select(url):
    ctx = get_context()
    ret = False
    try:
        rows = ctx.driver.find_elements(By.CSS_SELECTOR, "table.eventTABLE tbody tr")
    except Exception:
        return False

    candidates = []
    if rows:
        for row in rows:
            try:
                if row.find_elements(By.TAG_NAME, "th"):
                    continue
            except Exception:
                continue

            try:
                btn = row.find_element(By.CSS_SELECTOR, "button.red")
            except Exception:
                continue
            if btn is None:
                continue
            try:
                if not btn.is_enabled():
                    continue
            except Exception:
                pass

            btn_text = ""
            try:
                btn_text = (btn.text or "").strip()
            except Exception:
                pass
            if btn_text and any(txt in btn_text for txt in KHAM_SOLD_OUT_TEXTS):
                continue

            row_text = ""
            try:
                row_text = row.text
            except Exception:
                pass
            candidates.append((row_text, btn))

    if not candidates:
        try:
            time.sleep(0.3)
            ctx.driver.refresh()
        except Exception:
            pass
        return False

    target_btn = None
    if len(ctx.kham_date_keyword) > 0:
        for row_text, btn in candidates:
            if ctx.kham_date_keyword in row_text:
                target_btn = btn
                break
        if target_btn is None:
            try:
                time.sleep(0.3)
                ctx.driver.refresh()
            except Exception:
                pass
            return False
    else:
        idx = _select_target_index(len(candidates), ctx.kham_date_auto_select_mode)
        if idx < 0:
            return False
        target_btn = candidates[idx][1]

    try:
        target_btn.click()
        ret = True
    except Exception:
        ret = False
    return ret


def kham_area_select(url):
    ctx = get_context()
    ret = False
    try:
        rows = ctx.driver.find_elements(By.CSS_SELECTOR, "#salesTable tr.status_tr")
    except Exception:
        return False

    required_tickets = _kham_target_ticket_count()
    candidates = []
    if rows:
        for row in rows:
            if not _kham_is_area_row_available(row, required_tickets=required_tickets):
                continue

            name = ""
            try:
                name_cells = row.find_elements(By.CSS_SELECTOR, 'td[data-title^="票區"]')
                if name_cells:
                    name = name_cells[0].text.strip()
                else:
                    name = (row.text or "").strip()
            except Exception:
                pass
            candidates.append((name, row))

    if not candidates:
        if not rows and _kham_is_page_loaded() and _kham_page_has_sold_out_text():
            _kham_go_back()
            return False
        try:
            time.sleep(0.3)
            ctx.driver.refresh()
        except Exception:
            pass
        return False

    target_row = None
    if len(ctx.kham_area_keyword) > 0:
        for name, row in candidates:
            if ctx.kham_area_keyword in name:
                target_row = row
                break
        if target_row is None:
            try:
                time.sleep(0.3)
                ctx.driver.refresh()
            except Exception:
                pass
            return False
    else:
        idx = _select_target_index(len(candidates), ctx.kham_area_auto_select_mode)
        if idx < 0:
            return False
        target_row = candidates[idx][1]

    try:
        target_row.click()
        ret = True
    except Exception:
        ret = False
    return ret


def kham_quantity(url):
    ctx = get_context()
    ret = False
    try:
        buttons = ctx.driver.find_elements(By.CSS_SELECTOR, "div.ticket button")
    except Exception:
        buttons = None

    candidates = []
    if buttons:
        for btn in buttons:
            try:
                if not btn.is_enabled():
                    continue
            except Exception:
                pass
            text = ""
            try:
                text = btn.text
            except Exception:
                pass
            candidates.append((text, btn))

    if candidates:
        target_btn = None
        if len(ctx.kham_area_keyword) > 0:
            for text, btn in candidates:
                if ctx.kham_area_keyword in text:
                    target_btn = btn
                    break
        if target_btn is None:
            target_btn = candidates[0][1]

        try:
            target_btn.click()
            ret = True
        except Exception:
            ret = False

    if (ctx.captcha_assist_enabled or ctx.captcha_auto_ocr_enabled) and ctx._kham_captcha_input_empty(ctx.driver):
        if not ctx._run_kham_captcha_assist(ctx.driver):
            print("KHAM CAPTCHA assist did not fill the code; continuing with manual entry")

    return ret


def _kham_extract_seat_row(title):
    if not title:
        return None
    m = re.search(r'(\d+)\s*排', title)
    return m.group(1) if m else None


def _kham_extract_seat_number(title):
    if not title:
        return None
    m = re.search(r'(\d+)\s*號', title)
    return int(m.group(1)) if m else None


def _kham_longest_consecutive_run(entries):
    numbered = sorted(((n, s) for (n, s) in entries if n is not None), key=lambda e: e[0])
    best = []
    run = []
    prev = None
    for n, seat in numbered:
        if prev is not None and n == prev + 1:
            run.append(seat)
        else:
            run = [seat]
        prev = n
        if len(run) > len(best):
            best = run[:]
    return best


def kham_seat_select(url):
    ctx = get_context()
    if not ctx.kham_auto_select_seat:
        return False
    try:
        target = int(str(ctx.ticket_number).strip())
    except (TypeError, ValueError):
        return False
    if target <= 0:
        return False

    try:
        has_type = ctx.driver.execute_script("return (typeof currType !== 'undefined' && currType !== '');")
        if not has_type:
            return False
    except Exception:
        return False

    selected = 0
    try:
        count_el = ctx.driver.find_element(By.CSS_SELECTOR, "#SELECT_COUNT")
        selected = int((count_el.text or "0").strip() or 0)
    except Exception:
        pass

    remaining = target - selected
    if remaining <= 0:
        return False

    try:
        seats = ctx.driver.find_elements(By.CSS_SELECTOR, "#TBL td.empty:not(.selected)")
    except Exception:
        return False

    if not seats:
        if selected == 0 and _kham_is_seat_page_sold_out():
            _kham_go_back()
        return False

    rows = {}
    row_order = []
    for seat in seats:
        title = ""
        try:
            title = seat.get_attribute("title") or ""
        except Exception:
            pass
        row = _kham_extract_seat_row(title)
        num = _kham_extract_seat_number(title)
        key = row if row is not None else ""
        if key not in rows:
            rows[key] = []
            row_order.append(key)
        rows[key].append((num, seat))

    picked = []
    # 1) Prefer consecutive seats (連號) within the same row.
    for key in row_order:
        run = _kham_longest_consecutive_run(rows[key])
        if len(run) >= remaining:
            picked = run[:remaining]
            break

    # 2) Fallback: same-row packing when no consecutive run is large enough.
    if not picked:
        for key in row_order:
            if len(rows[key]) >= remaining:
                picked = [seat for (_num, seat) in rows[key][:remaining]]
                break

    # 3) Last resort: pack as few rows as possible, most-populated rows first.
    if not picked:
        for key in sorted(row_order, key=lambda k: -len(rows[k])):
            for (_num, seat) in rows[key]:
                if len(picked) >= remaining:
                    break
                picked.append(seat)
            if len(picked) >= remaining:
                break

    clicked = 0
    for seat in picked:
        try:
            if seat.is_enabled() and seat.is_displayed():
                seat.click()
                clicked += 1
        except Exception:
            continue

    return clicked > 0


def _kham_press_add_cart():
    ctx = get_context()
    if not ctx.kham_auto_press_add_cart:
        return False

    try:
        chk = ctx.driver.find_element(By.CSS_SELECTOR, "#CHK")
        if not (chk.get_attribute("value") or "").strip():
            return False
    except Exception:
        return False

    try:
        login_inputs = ctx.driver.find_elements(By.CSS_SELECTOR, "#LOGIN_ID, #LOGIN_PWD")
        for el in login_inputs:
            if not (el.get_attribute("value") or "").strip():
                return False
    except Exception:
        pass

    for selector in ("#addcart button", "#addcart"):
        try:
            btn = ctx.driver.find_element(By.CSS_SELECTOR, selector)
            if btn is not None and btn.is_enabled():
                btn.click()
                return True
        except Exception:
            continue
    return False


def kham_add_cart(url):
    ctx = get_context()
    try:
        selected = int((ctx.driver.find_element(By.CSS_SELECTOR, "#SELECT_COUNT").text or "0").strip() or 0)
    except Exception:
        return False
    if selected <= 0:
        return False

    return _kham_press_add_cart()


def kham_choice_page(url):
    ctx = get_context()
    if ctx.kham_auto_press_computer_seat:
        try:
            ctx.driver.execute_script(
                "if (typeof buyC !== 'undefined' && document.getElementById('BUY_TYPE_2')) { buyC = 2; }"
            )
        except Exception:
            pass

    if ctx.kham_area_auto_select_enable:
        return kham_area_select(url)
    return False


def kham_computer_seat(url):
    ctx = get_context()
    if _kham_is_computer_seat_page_sold_out():
        _kham_go_back()
        return False

    try:
        amount = ctx.driver.find_element(By.CSS_SELECTOR, "#AMOUNT")
        current = (amount.get_attribute("value") or "").strip()
        if not current or current == "0":
            ctx.driver.execute_script(
                "var el = arguments[0], v = arguments[1];"
                "el.value = v;"
                "el.dispatchEvent(new Event('change', {bubbles: true}));",
                amount,
                str(ctx.ticket_number),
            )
    except Exception:
        pass

    if (ctx.captcha_assist_enabled or ctx.captcha_auto_ocr_enabled) and ctx._kham_captcha_input_empty(ctx.driver):
        if not ctx._run_kham_captcha_assist(ctx.driver):
            print("KHAM CAPTCHA assist did not fill the code; continuing with manual entry")

    try:
        amount = ctx.driver.find_element(By.CSS_SELECTOR, "#AMOUNT")
        qty = int((amount.get_attribute("value") or "0").strip() or 0)
    except Exception:
        return False
    if qty <= 0:
        return False

    return _kham_press_add_cart()


def _kham_handle_sold_out_dialog(url):
    ctx = get_context()
    if ctx.driver is None:
        return False
    sold_out_markers = KHAM_SOLD_OUT_TEXTS + KHAM_INSUFFICIENT_SEAT_TEXTS
    for selector in ("#dialog-message", ".swal2-container", ".swal-overlay"):
        try:
            el = ctx.driver.find_element(By.CSS_SELECTOR, selector)
            if not el.is_displayed():
                continue
            text = (el.text or "").strip()
            if not text:
                continue
            if "結帳" in text or "購物車" in text:
                return False
            if not any(marker in text for marker in sold_out_markers):
                continue

            clicked = False
            for btn_sel in (
                ".ui-dialog-buttonpane button",
                ".swal2-confirm",
                ".swal-button--confirm",
                ".swal-button",
            ):
                try:
                    for btn in ctx.driver.find_elements(By.CSS_SELECTOR, btn_sel):
                        if btn.is_displayed() and btn.is_enabled():
                            btn.click()
                            clicked = True
                            break
                    if clicked:
                        break
                except Exception:
                    continue
            if not clicked:
                try:
                    for btn in el.find_elements(By.TAG_NAME, "button"):
                        if btn.is_displayed() and btn.is_enabled():
                            btn.click()
                            break
                except Exception:
                    pass

            print("KHAM: dismissed sold-out dialog (%s)" % text.replace("\n", " "))
            if "UTK0205_.aspx" in (url or "") or "UTK0201_001.aspx" in (url or ""):
                _kham_go_back()
            return True
        except Exception:
            continue
    return False
