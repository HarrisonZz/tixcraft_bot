"""Tixcraft (拓元售票) automation flows."""

import re
import time
from datetime import datetime
from urllib.parse import urlparse

from selenium.webdriver.common.by import By

from bot_modules.common import (
    CONST_FROM_TOP_TO_BOTTOM,
    CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS,
    _select_target_index,
    click_matching_control,
    is_page_loaded,
    navigate_back_and_refresh,
    page_has_any_text,
    parse_target_ticket_count,
)
from bot_modules.runtime import get_context

_diag_counts = {}

# Sale times come from tixcraft.sale_time in settings.json only; nothing read
# from the page arms the wait.
_tixcraft_sale_date_re = re.compile(r'\d{4}[/\-]\d{1,2}[/\-]\d{1,2}')
_tixcraft_sale_time_re = re.compile(r'\d{1,2}:\d{2}(?::\d{2})?')

TIXCRAFT_SOLD_OUT_TEXTS = (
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
    "無剩餘座位",
    "目前無座位",
    "票券已售完",
    "暫無可售票券",
    "無可售票券",
    "sold out",
    "soldout",
    "no tickets available",
)
TIXCRAFT_INSUFFICIENT_SEAT_TEXTS = (
    "座位不足",
    "剩餘座位不足",
    "票券不足",
    "票券數量不足",
    "張數不足",
    "剩餘張數不足",
    "可售張數不足",
)
TIXCRAFT_SOLD_OUT_CLASSES = ("soldout", "sold-out", "sold_out", "disabled")
TIXCRAFT_BACK_BUTTON_TEXTS = (
    "重新選擇區域",
    "重選區域",
    "重新選擇",
    "回區域",
    "返回區域",
    "回上一頁",
    "返回上一頁",
    "上一頁",
    "select another",
    "back to",
)

CONFIRM_TICKET_BUTTON_SELECTORS = (
    "#TicketForm_submit",
    '#TicketForm button[type="submit"]',
    '#TicketForm input[type="submit"]',
    "#TicketForm button.btn-primary",
    "#TicketForm a.btn-primary",
    "#TicketForm .btn-primary",
)
CONFIRM_TICKET_BUTTON_TEXTS = ("確認張數", "確認", "下一步", "送出", "立即訂購")


def _date_diag(msg):
    # Diagnostic output for the date page. The main loop runs every 0.1s, so
    # each distinct message is printed at most 3 times to avoid flooding.
    count = _diag_counts.get(msg, 0) + 1
    _diag_counts[msg] = count
    if count <= 3:
        print("[diag]", msg)
    elif count == 4:
        print("[diag] (repeated, suppressing):", msg)


def _describe_button(btn):
    try:
        return "tag=%s class=%r text=%r data-href=%r enabled=%s displayed=%s" % (
            btn.tag_name,
            btn.get_attribute("class"),
            (btn.text or "").strip(),
            btn.get_attribute("data-href"),
            btn.is_enabled(),
            btn.is_displayed(),
        )
    except Exception as exc:
        return "describe fail: %s" % exc


def _is_tixcraft_game_button(btn):
    if not btn.is_enabled():
        return False
    cls = (btn.get_attribute('class') or '').split()
    if 'search-btn' in cls:
        return False
    data_href = btn.get_attribute('data-href')
    if data_href is not None and '/ticket/' not in data_href:
        return False
    return True


def _find_tixcraft_game_buttons(scope):
    for selector in ('.btn-next', 'button[data-href]', 'button.btn-primary', 'a.btn-primary'):
        try:
            buttons = scope.find_elements(By.CSS_SELECTOR, selector)
            enabled_buttons = [btn for btn in buttons if _is_tixcraft_game_button(btn)]
            if enabled_buttons:
                return enabled_buttons
        except Exception:
            pass
    return []


def _click_tixcraft_game_button(el, current_url):
    ctx = get_context()
    try:
        el.click()
        return True
    except Exception as exc:
        print("try to click game button fail:", exc)
        try:
            data_href = el.get_attribute('data-href')
            if data_href:
                if data_href.startswith('http://') or data_href.startswith('https://'):
                    ctx.driver.get(data_href)
                else:
                    parsed = urlparse(current_url)
                    base = "%s://%s" % (parsed.scheme, parsed.netloc)
                    if not data_href.startswith('/'):
                        data_href = '/' + data_href
                    ctx.driver.get(base + data_href)
                return True
        except Exception as exc2:
            print("fallback navigate data-href fail:", exc2)
    return False


# from detail to game
def tixcraft_redirect(url):
    ctx = get_context()
    parsed = urlparse(url)
    path_parts = [p for p in parsed.path.split("/") if p]
    if len(path_parts) >= 3 and path_parts[0] == "activity" and path_parts[1] == "detail":
        game_name = path_parts[2]
        entry_url = "%s://%s/activity/game/%s" % (parsed.scheme, parsed.netloc, game_name)
        ctx.driver.get(entry_url)
        return True
    return False


def _tixcraft_parse_sale_datetime(text):
    # Extract a sale date/time (naive local time) from a short text snippet.
    # Handles "2026/12/01 (二) 12:00", "2026-12-01 12:00:00", "2026/12/01",
    # and time-only snippets like "12:00" (interpreted as today).
    if not text:
        return None

    date_match = _tixcraft_sale_date_re.search(text)
    if date_match is None:
        time_match = _tixcraft_sale_time_re.search(text)
        if time_match is None:
            return None
        now = datetime.now()
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                parsed = datetime.strptime(time_match.group(0), fmt)
                return now.replace(hour=parsed.hour, minute=parsed.minute,
                                   second=parsed.second, microsecond=0)
            except ValueError:
                continue
        return None

    date_str = date_match.group(0).replace("-", "/")
    # A weekday like "(二)" may sit between the date and the time.
    tail = text[date_match.end(): date_match.end() + 40]
    time_match = _tixcraft_sale_time_re.search(tail)
    time_str = time_match.group(0) if time_match else ""

    for raw, fmt in (
        (date_str + " " + time_str, "%Y/%m/%d %H:%M:%S"),
        (date_str + " " + time_str, "%Y/%m/%d %H:%M"),
        (date_str, "%Y/%m/%d"),
    ):
        raw = raw.strip()
        if not raw:
            continue
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


TIXCRAFT_SALE_WAIT_LOG_INTERVAL_S = 30.0
_tixcraft_sale_wait_log = {"sale_time": None, "interval": None, "next_log": 0.0}

TIXCRAFT_SALE_REFRESH_DEFAULT_TIERS = CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS

_tixcraft_sale_refresh_schedule = {"key": None, "next_refresh_at": 0.0}


def _tixcraft_sale_refresh_interval(remaining, tiers):
    """Minimum seconds between refreshes while remaining seconds are left.

    Pure helper. The tightest tier whose before_s still covers the remaining
    time wins; 0.0 means the page must not be refreshed, and so does a sale
    that is further away than every tier. Unusable tiers are ignored.
    """
    if remaining is None:
        return 0.0
    best = None
    for tier in tiers or ():
        try:
            before_s = float(tier["before_s"])
            interval_s = max(float(tier["interval_s"]), 0.0)
        except (KeyError, TypeError, ValueError):
            continue
        if remaining <= before_s and (best is None or before_s < best[0]):
            best = (before_s, interval_s)
    return 0.0 if best is None else best[1]


def _tixcraft_sale_refresh_due(schedule, key, now, interval):
    """Pure scheduler: say whether a refresh is due and update the schedule.

    A new key (the sale time or the tier changed) makes the next refresh due
    immediately, so moving to a faster tier never waits for the old, slower
    schedule.
    """
    if schedule["key"] != key:
        schedule["key"] = key
        schedule["next_refresh_at"] = now
    if now < schedule["next_refresh_at"]:
        return False
    schedule["next_refresh_at"] = now + interval
    return True


def _tixcraft_configured_sale_time():
    """Sale time configured in settings.json (tixcraft.sale_time), if any.

    This is the only source that arms the wait: when it is empty the bot never
    waits, even when the page itself advertises a sale time.
    """
    ctx = get_context()
    raw = getattr(ctx, "tixcraft_sale_time", "")
    if not raw:
        return None
    return _tixcraft_parse_sale_datetime(str(raw))


def _tixcraft_sale_wait_state():
    """(sale_time, remaining_seconds) while a configured future sale time is known.

    Only tixcraft.sale_time from settings.json arms the wait. Returns None when
    nothing is configured or the sale has already started.
    """
    sale_time = _tixcraft_configured_sale_time()
    if sale_time is None:
        return None
    remaining = (sale_time - datetime.now()).total_seconds()
    if remaining <= 0:
        return None
    return sale_time, remaining


def _tixcraft_log_sale_wait(sale_time, remaining, interval):
    sale_str = sale_time.strftime("%Y/%m/%d %H:%M:%S")
    now = time.time()
    log = _tixcraft_sale_wait_log
    if (
        log["sale_time"] != sale_str
        or log["interval"] != interval
        or now >= log["next_log"]
    ):
        if interval <= 0:
            print(
                "not on sale yet: sale time %s (%d seconds remaining); waiting without refreshing"
                % (sale_str, int(remaining))
            )
        else:
            print(
                "not on sale yet: sale time %s (%d seconds remaining); refreshing every %s seconds"
                % (sale_str, int(remaining), interval)
            )
        log["sale_time"] = sale_str
        log["interval"] = interval
        log["next_log"] = now + TIXCRAFT_SALE_WAIT_LOG_INTERVAL_S


def _tixcraft_sale_wait_should_refresh():
    """True when the bot may refresh the page right now.

    While a future sale time is known the bot refreshes on a schedule that gets
    faster as the sale approaches. The wait never sleeps, so the main loop keeps
    running and alerts, Cloudflare checks and window changes are still handled.
    Once the sale has started the normal full-speed behaviour applies.
    """
    pending = _tixcraft_sale_wait_state()
    schedule = _tixcraft_sale_refresh_schedule
    if pending is None:
        schedule["key"] = None
        schedule["next_refresh_at"] = 0.0
        return True

    sale_time, remaining = pending
    ctx = get_context()
    interval = 0.0
    if getattr(ctx, "tixcraft_sale_wait_refresh_enabled", True):
        tiers = getattr(ctx, "tixcraft_sale_wait_refresh_tiers", TIXCRAFT_SALE_REFRESH_DEFAULT_TIERS)
        interval = _tixcraft_sale_refresh_interval(remaining, tiers)
    _tixcraft_log_sale_wait(sale_time, remaining, interval)
    if interval <= 0:
        return False
    key = (sale_time.strftime("%Y/%m/%d %H:%M:%S"), interval)
    return _tixcraft_sale_refresh_due(schedule, key, time.time(), interval)


_tixcraft_unhandled_page = {"url": None, "what": None}


def _tixcraft_report_unhandled_page(url, what):
    """Say once per page that the bot found no control it knows how to drive.

    The page is deliberately left untouched: it may be a seat map the user is
    working on by hand, and an automatic refresh would throw that away.
    """
    if _tixcraft_unhandled_page["url"] == url and _tixcraft_unhandled_page["what"] == what:
        return
    _tixcraft_unhandled_page["url"] = url
    _tixcraft_unhandled_page["what"] = what
    print("Tixcraft: no %s on this page; leaving it for manual control (url=%s)" % (what, url))


def date_auto_select(url):
    ctx = get_context()
    parsed = urlparse(url)
    path_parts = [p for p in parsed.path.split("/") if p]

    if len(path_parts) >= 3 and path_parts[0] == "activity" and path_parts[1] == "game":
        clicked = False
        if len(ctx.date_keyword) == 0:
            game_scope = ctx.driver
            try:
                game_scope = ctx.driver.find_element(By.ID, 'gameList')
            except Exception:
                pass
            buttons = _find_tixcraft_game_buttons(game_scope)
            target_idx = _select_target_index(len(buttons), ctx.date_auto_select_mode)
            _date_diag("date page %s: buttons=%d target_idx=%d mode=%s" % (url, len(buttons), target_idx, ctx.date_auto_select_mode))
            if target_idx >= 0:
                _date_diag("date target button: " + _describe_button(buttons[target_idx]))
                clicked = _click_tixcraft_game_button(buttons[target_idx], url)
                _date_diag("date click result: clicked=%s (url before click: %s)" % (clicked, url))
        else:
            date_list = None
            try:
                date_list = ctx.driver.find_elements(By.CSS_SELECTOR, '#gameList table tbody tr')
            except Exception:
                print("find #gameList fail")

            if date_list:
                matched_buttons = []
                for row in date_list:
                    row_text = ""
                    try:
                        row_text = row.text
                    except Exception:
                        print("get text fail")
                        break

                    if len(row_text) > 0 and ctx.date_keyword in row_text:
                        row_buttons = _find_tixcraft_game_buttons(row)
                        if row_buttons:
                            matched_buttons.append(row_buttons[0])
                            if ctx.date_auto_select_mode == CONST_FROM_TOP_TO_BOTTOM:
                                break

                target_idx = _select_target_index(len(matched_buttons), ctx.date_auto_select_mode)
                _date_diag("date page %s: keyword=%r rows=%d matched=%d target_idx=%d" % (
                    url, ctx.date_keyword, len(date_list) if date_list else 0, len(matched_buttons), target_idx))
                if target_idx >= 0:
                    _date_diag("date target button: " + _describe_button(matched_buttons[target_idx]))
                    clicked = _click_tixcraft_game_button(matched_buttons[target_idx], url)
                    _date_diag("date click result: clicked=%s (url before click: %s)" % (clicked, url))

        if clicked:
            return True

        if not _tixcraft_sale_wait_should_refresh():
            return False

        _date_diag("date page: no clickable target, refreshing (url=%s)" % url)
        try:
            time.sleep(0.3)
            ctx.driver.refresh()
        except Exception:
            pass
    return False


def _tixcraft_target_ticket_count():
    return parse_target_ticket_count(get_context().ticket_number)


def _tixcraft_parse_area_remaining(text):
    # Parse remaining seat count from a Tixcraft area link's text, e.g.
    # "搖滾A區 4800 剩餘 1" -> 1, "搖滾A區 已售完" -> 0, "A1 Zone $3800" -> None.
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if any(marker in low for marker in TIXCRAFT_SOLD_OUT_TEXTS + TIXCRAFT_INSUFFICIENT_SEAT_TEXTS):
        return 0
    m = re.search(r'(?:剩餘?|尚餘|僅剩|餘)\s*[:：]?\s*(\d+)\s*(?:張|位|席|個)?', raw)
    if m:
        return int(m.group(1))
    m = re.search(r'\b(\d+)\s*(?:seat(?:s)?|ticket(?:s)?)\s*(?:left|remaining)\b', raw, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def _tixcraft_area_row_text(row):
    """Text of an area link, falling back to textContent when .text is empty.

    Selenium's .text only returns rendered text, so a link whose label it does
    not report comes back empty: no keyword could ever match it, and the
    remaining-seat count would be invisible too.
    """
    try:
        text = row.text or ""
    except Exception:
        text = ""
    if text.strip():
        return text

    try:
        content = get_context().driver.execute_script(
            'return arguments[0].textContent || arguments[0].innerText || "";',
            row,
        )
    except Exception:
        return ""
    return content or ""


def _tixcraft_area_group_label(row):
    """Text of the zone label the row belongs to, or "".

    Tixcraft puts the price on a ``div.zone-label`` that sits just above the
    ``ul.area-list`` holding the links, so a keyword typed as a price never
    appears on the link itself and only matches through this label.
    """
    try:
        label = get_context().driver.execute_script(
            'var a = arguments[0];'
            'var list = a.closest("ul");'
            'if (!list) { return ""; }'
            'var prev = list.previousElementSibling;'
            'return prev ? (prev.textContent || "") : "";',
            row,
        )
    except Exception:
        return ""
    return label or ""


def _tixcraft_area_link_unavailable_reason(row, required_tickets=1):
    """Why an area link cannot be used, or None when it can.

    The reason is what the area diagnostic prints, so a keyword that matched
    a row which was then skipped for lack of seats stays visible.
    """
    try:
        if not row.is_enabled():
            return "link is disabled"
        if not row.is_displayed():
            return "link is not visible"
    except Exception as exc:
        return "link state unavailable (%s)" % exc

    try:
        cls = (row.get_attribute("class") or "").lower()
        if any(marker in cls for marker in TIXCRAFT_SOLD_OUT_CLASSES):
            return "sold-out class"
    except Exception:
        pass

    remaining = _tixcraft_parse_area_remaining(_tixcraft_area_row_text(row))
    if remaining is not None:
        if remaining <= 0:
            return "sold out"
        if remaining < required_tickets:
            return "only %d left, need %d" % (remaining, required_tickets)
    return None


def _tixcraft_is_area_link_available(row, required_tickets=1):
    return _tixcraft_area_link_unavailable_reason(row, required_tickets) is None


def _tixcraft_page_has_sold_out_text():
    return page_has_any_text(
        get_context().driver,
        TIXCRAFT_SOLD_OUT_TEXTS + TIXCRAFT_INSUFFICIENT_SEAT_TEXTS,
        case_insensitive=True,
    )


def _tixcraft_is_ticket_page_sold_out(form_select):
    # On /ticket/ticket/..., detect when the selected area has no tickets left.
    if form_select is not None:
        try:
            if not form_select.is_displayed() or not form_select.is_enabled():
                return True
        except Exception:
            pass
        try:
            options = form_select.find_elements(By.TAG_NAME, "option")
        except Exception:
            options = []

        if options:
            has_positive = False
            saw_numeric = False
            for opt in options:
                val = (opt.get_attribute("value") or opt.text or "").strip()
                try:
                    if int(val) > 0:
                        has_positive = True
                        break
                    saw_numeric = True
                except ValueError:
                    continue
            if saw_numeric:
                return not has_positive
            # Options that are not numeric quantities (e.g. a placeholder such
            # as 請選擇) say nothing about availability; fall back to the page
            # text check below instead of declaring the area sold out.

    if is_page_loaded(get_context().driver) and _tixcraft_page_has_sold_out_text():
        return True
    return False


def _tixcraft_go_back_to_area(url=""):
    ctx = get_context()
    try:
        area_links = ctx.driver.find_elements(By.CSS_SELECTOR, 'a[href*="/ticket/area/"]')
        for el in area_links:
            try:
                if el.is_displayed() and el.is_enabled():
                    el.click()
                    print("Tixcraft: area sold out, clicked link back to area page")
                    return True
            except Exception:
                continue
    except Exception:
        pass

    clicked_label = click_matching_control(ctx.driver, TIXCRAFT_BACK_BUTTON_TEXTS, case_insensitive=True)
    if clicked_label is not None:
        print("Tixcraft: area sold out, clicked '%s' to go back" % clicked_label)
        return True

    return navigate_back_and_refresh(
        ctx.driver,
        refresh_url_markers=("/ticket/area/",),
        before_url=url or "",
        log_prefix="Tixcraft: area sold out,",
    )


TIXCRAFT_COMPUTER_SEAT_TEXTS = ("電腦配位", "電腦選位", "自動配位")

# The main loop runs every 0.1s, so a control that does not navigate away
# would otherwise be clicked again and again.
_tixcraft_seat_mode_clicked = {"url": None}


def tixcraft_select_seat_mode(url):
    """Prefer 電腦配位 when the page offers a seat-assignment choice.

    tixcraft events can offer 電腦配位 (seats assigned by the system, the
    faster path) and/or 自行選位 (a manual seat map). The bot only clicks a
    visible, enabled control labelled 電腦配位, and only when the option is
    enabled in settings. Manual seat maps are never automated: such a page is
    left for the user.
    """
    ctx = get_context()
    if '/ticket/ticket/' in url:
        return False
    if _tixcraft_seat_mode_clicked["url"] == url:
        return False
    if not getattr(ctx, "tixcraft_auto_press_computer_seat", True):
        return False
    if not is_page_loaded(ctx.driver):
        return False

    try:
        candidates = ctx.driver.find_elements(
            By.CSS_SELECTOR,
            "a, button, label, input[type='button'], input[type='submit'], input[type='radio']",
        )
    except Exception:
        return False

    for el in candidates:
        try:
            if not el.is_displayed() or not el.is_enabled():
                continue
            label = (el.text or el.get_attribute("value") or "").strip()
            if not label or not any(text in label for text in TIXCRAFT_COMPUTER_SEAT_TEXTS):
                continue
            if (el.tag_name or "").lower() == "input" and (el.get_attribute("type") or "").lower() == "radio":
                if el.is_selected():
                    return False
            if _click_confirm_button_element(el):
                _tixcraft_seat_mode_clicked["url"] = url
                print("Tixcraft: selected 電腦配位 (url=%s)" % url)
                return True
        except Exception:
            continue
    return False


# A plain click on a tixcraft area link can silently do nothing: no exception
# is raised and the page keeps the same URL, which used to turn into an endless
# loop of clicking the same area. Every click is therefore verified, a click
# that did not move the page is retried with a script click, and repeated
# failures stop the bot instead of hammering the page.
TIXCRAFT_AREA_CLICK_VERIFY_TIMEOUT_S = 2.0
TIXCRAFT_AREA_CLICK_VERIFY_INTERVAL_S = 0.15
TIXCRAFT_MAX_AREA_CLICK_FAILURES_PER_URL = 2

_tixcraft_area_click_state = {
    "url": None,
    "failures": 0,
    "warned": False,
}


def _tixcraft_area_page_moved(url):
    """True once the browser has left the area page after an area click."""
    ctx = get_context()
    deadline = time.time() + TIXCRAFT_AREA_CLICK_VERIFY_TIMEOUT_S
    while True:
        try:
            current = ctx.driver.current_url or ""
        except Exception:
            return False
        if current and current != url and '/ticket/area/' not in current:
            return True
        if time.time() >= deadline:
            return False
        time.sleep(TIXCRAFT_AREA_CLICK_VERIFY_INTERVAL_S)


def _tixcraft_click_area_link(el, url):
    """Click an area link and report whether the page actually moved on."""
    ctx = get_context()
    try:
        el.click()
    except Exception:
        print("click area a link fail, start to retry...")
        time.sleep(0.2)
        try:
            ctx.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
            el.click()
        except Exception:
            try:
                ctx.driver.execute_script("arguments[0].click();", el)
            except Exception as exc3:
                print("click area a link fail, after retry still fail.")
                print(exc3)
                return False

    if _tixcraft_area_page_moved(url):
        return True

    # The click was accepted but the page did not move on.
    print("Tixcraft: the area click did not move the page; retrying with a script click (url=%s)" % url)
    try:
        ctx.driver.execute_script("arguments[0].click();", el)
    except Exception as exc:
        print("script click on area link fail:", exc)
        return False
    return _tixcraft_area_page_moved(url)


_TIXCRAFT_AREA_TEXT_NOISE = (",", "，", "$", "元", " ", "\u3000", "\t", "\n", "\r")


def _tixcraft_normalize_area_text(text):
    """Drop formatting noise so area keywords match regardless of separators."""
    normalized = str(text or "")
    for token in _TIXCRAFT_AREA_TEXT_NOISE:
        normalized = normalized.replace(token, "")
    return normalized


def _tixcraft_area_keyword_matches(keyword, row_text):
    """True when keyword appears in row_text, ignoring formatting noise.

    Thousands separators, currency symbols and whitespace are dropped on both
    sides, so a keyword like "3880" matches a row that shows "$3,880". An empty
    keyword, or one made only of formatting noise, matches every row.
    """
    if not keyword:
        return True
    normalized_keyword = _tixcraft_normalize_area_text(keyword)
    if not normalized_keyword:
        return True
    if not row_text:
        return False
    return normalized_keyword in _tixcraft_normalize_area_text(row_text)


_tixcraft_area_diag = {"url": None, "keyword": None}


def _tixcraft_report_area_keyword_miss(url, keyword, rows_info):
    """Say once per page and keyword why no area link qualified.

    The main loop calls this on every refresh, so the full breakdown is
    printed once and later passes stay silent.
    """
    diag = _tixcraft_area_diag
    if diag["url"] == url and diag["keyword"] == keyword:
        return
    diag["url"] = url
    diag["keyword"] = keyword

    print("Tixcraft: keyword '%s' matched no usable area (url=%s)" % (keyword, url))
    for row_text, reason in rows_info[:10]:
        flat = " ".join(str(row_text or "").split()) or "(no text)"
        print("  - %s -> %s" % (flat, reason))
    if len(rows_info) > 10:
        print("  ... and %d more" % (len(rows_info) - 10))


# PS: auto refresh condition 1: no keyword + no hyperlink.
# PS: auto refresh condition 2: with keyword + no matching hyperlink.
def area_auto_select(url):
    ctx = get_context()
    parsed = urlparse(url)
    if '/ticket/area/' in parsed.path:
        el = None
        for selector in ('.zone', '.area-list', '#select_form_auto'):
            try:
                el = ctx.driver.find_element(By.CSS_SELECTOR, selector)
                if el is not None:
                    break
            except Exception:
                pass
        if el is None:
            if is_page_loaded(ctx.driver):
                _tixcraft_report_unhandled_page(url, "area list (.zone / .area-list / #select_form_auto)")
            return False

        if el is not None:
            areas = []
            is_need_refresh = False
            required_tickets = _tixcraft_target_ticket_count()
            diag_rows = []

            area_list = None
            try:
                area_list = el.find_elements(By.TAG_NAME, "a")
            except Exception:
                pass

            if area_list is not None:
                for row in area_list:
                    row_text = _tixcraft_area_row_text(row)

                    unavailable_reason = _tixcraft_area_link_unavailable_reason(
                        row, required_tickets=required_tickets
                    )
                    if unavailable_reason is not None:
                        if len(ctx.area_keyword) > 0:
                            diag_rows.append((row_text, unavailable_reason))
                        continue

                    if len(ctx.area_keyword) == 0:
                        areas.append(row)
                    else:
                        # The price lives on the zone label above the list,
                        # so the label is matched together with the link text.
                        group_label = _tixcraft_area_group_label(row)
                        match_text = "%s %s" % (row_text, group_label) if group_label else row_text
                        if _tixcraft_area_keyword_matches(ctx.area_keyword, match_text):
                            areas.append(row)
                            if ctx.area_auto_select_mode == CONST_FROM_TOP_TO_BOTTOM:
                                print("only need first item, break area list loop.")
                                break
                        else:
                            diag_rows.append((match_text, "keyword not found"))

            if len(areas) == 0:
                if len(ctx.area_keyword) == 0:
                    print("list is empty, do refresh!")
                else:
                    print("(with keyword) no matching area, do refresh!")
                    _tixcraft_report_area_keyword_miss(url, ctx.area_keyword, diag_rows)
                is_need_refresh = True

            area_target = None
            if len(areas) > 0:
                target_row_index = _select_target_index(len(areas), ctx.area_auto_select_mode)
                area_target = areas[target_row_index]

            if area_target is not None:
                state = _tixcraft_area_click_state
                if state["url"] != url:
                    state["url"] = url
                    state["failures"] = 0
                    state["warned"] = False

                if state["failures"] >= TIXCRAFT_MAX_AREA_CLICK_FAILURES_PER_URL:
                    if not state["warned"]:
                        print(
                            "Tixcraft: clicking an area did not move the page %d times; "
                            "leaving it for manual control (url=%s)"
                            % (state["failures"], url)
                        )
                        state["warned"] = True
                    return False

                try:
                    print("area text", area_target.text)
                except Exception:
                    print("get area text fail")

                if _tixcraft_click_area_link(area_target, url):
                    state["failures"] = 0
                    return True

                state["failures"] += 1
                return False

            if is_need_refresh:
                if not _tixcraft_sale_wait_should_refresh():
                    return False
                try:
                    time.sleep(0.3)
                    ctx.driver.refresh()
                except Exception:
                    pass
    return False


def ticket_number_auto_fill(url, form_select):
    ctx = get_context()
    # check agree
    form_checkbox = None
    try:
        form_checkbox = ctx.driver.find_element(By.ID, 'TicketForm_agree')
        if form_checkbox is not None and not form_checkbox.is_selected():
            try:
                form_checkbox.click()
            except Exception:
                print("click TicketForm_agree fail")
    except Exception:
        print("find TicketForm_agree fail")

    # 使用 plan B: only set via JS if checkbox is still unchecked.
    try:
        if form_checkbox is None or not form_checkbox.is_selected():
            ctx.driver.execute_script(
                'var cb = document.getElementById("TicketForm_agree");'
                'if (cb && !cb.checked) { cb.checked = true; cb.dispatchEvent(new Event("change", {bubbles: true})); }'
            )
    except Exception as exc:
        print("javascript check TicketForm_agree fail")
        print(exc)

    # select options
    select = None
    try:
        select = ctx.Select(form_select)
    except Exception:
        print("select fail")

    if select is not None:
        selected = False
        target = str(ctx.ticket_number).strip()
        for attempt in (
            lambda: select.select_by_visible_text(target),
            lambda: select.select_by_value(target),
        ):
            try:
                attempt()
                selected = True
                break
            except Exception as exc:
                print("select ticket_number attempt fail:", exc)

        if not selected and target != "1":
            # The area cannot supply the requested quantity; say so before
            # silently buying a single ticket instead.
            print("Tixcraft: %s tickets are not available here; falling back to 1 ticket" % target)
            for attempt in (
                lambda: select.select_by_visible_text("1"),
                lambda: select.select_by_value("1"),
            ):
                try:
                    attempt()
                    selected = True
                    break
                except Exception as exc:
                    print("select fallback ticket_number attempt fail:", exc)

        if not selected:
            print("unable to select ticket_number:", target)

    # Focus verify code input so the user can enter the verification code manually.
    try:
        form_verifyCode = ctx.driver.find_element(By.ID, 'TicketForm_verifyCode')
        if form_verifyCode is not None:
            try:
                form_verifyCode.click()
            except Exception:
                print("click form_verifyCode fail")
    except Exception:
        print("find form_verifyCode fail")


def tixcraft_verify(url):
    ctx = get_context()
    ret = False
    captcha_password_string = None

    try:
        form_select = ctx.driver.find_element(By.CSS_SELECTOR, '.zone-verify')
        if form_select is not None:
            try:
                html_text = form_select.text
                for old, new in (
                    (u'「', u'【'), (u'〔', u'【'), (u'［', u'【'), (u'〖', u'【'), (u'[', u'【'),
                    (u'」', u'】'), (u'〕', u'】'), (u'］', u'】'), (u'〗', u'】'), (u']', u'】'),
                ):
                    html_text = html_text.replace(old, new)
                if u'【' in html_text and u'】' in html_text:
                    pass
            except Exception:
                print("get text fail")
    except Exception:
        print("find verify fail")

    if captcha_password_string is not None:
        try:
            form_input = ctx.driver.find_element(By.CSS_SELECTOR, '#checkCode')
            if form_input is not None:
                default_value = form_input.get_attribute('value')
                if default_value is not None and len(default_value) == 0:
                    form_input.send_keys(captcha_password_string)
                    print("send captcha keys:" + captcha_password_string)
                    time.sleep(0.2)
                    ret = True
            else:
                print("find captcha input field fail")
        except Exception:
            print("find verify fail")

    if ret:
        for _ in range(5):
            try:
                form_input = ctx.driver.find_element(By.CSS_SELECTOR, '#submitButton')
                if form_input is not None:
                    if form_input.is_enabled():
                        form_input.click()
                        break
                else:
                    print("find submit button none")
            except Exception as exc:
                print("find submit button fail")
                print(exc)

    return ret


def _run_captcha_assist(driver_instance):
    ctx = get_context()
    if not (ctx.captcha_assist_enabled or ctx.captcha_auto_ocr_enabled):
        return None

    # Any failure must fall back to manual entry; never abort the purchase loop.
    try:
        assist = ctx.CaptchaAssist(
            timeout_s=ctx.captcha_prompt_timeout_s,
            max_retries=ctx.captcha_max_retries,
            auto_ocr=ctx.captcha_auto_ocr_enabled,
            prompt_enabled=ctx.captcha_assist_enabled,
        )
        return assist.run(driver_instance)
    except Exception as exc:
        print("CAPTCHA assist failed: %s" % exc)
        return None


def _tixcraft_focus_confirm_button():
    """Bring the confirm button into view and focus it, without clicking it.

    The operator reads the verification code on the page and presses the button
    themselves, so the bot only parks the view there.
    """
    ctx = get_context()
    for selector in CONFIRM_TICKET_BUTTON_SELECTORS:
        try:
            el = ctx.driver.find_element(By.CSS_SELECTOR, selector)
        except Exception:
            continue
        try:
            ctx.driver.execute_script(
                'var el = arguments[0];'
                'el.scrollIntoView({block: "center", inline: "center"});'
                'el.focus();'
                'try { window.focus(); } catch (e) {}',
                el,
            )
            return True
        except Exception as exc:
            print("focus confirm button fail:", exc)
    return False


def _click_confirm_button_element(el):
    ctx = get_context()
    try:
        el.click()
        return True
    except Exception:
        pass
    try:
        ctx.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();",
            el,
        )
        return True
    except Exception:
        return False


def tixcraft_press_confirm_button():
    """Find and click the tixCraft '確認張數' (confirm quantity) button."""
    ctx = get_context()
    ret = False

    for selector in CONFIRM_TICKET_BUTTON_SELECTORS:
        try:
            el = ctx.driver.find_element(By.CSS_SELECTOR, selector)
        except Exception:
            continue
        if el is not None and el.is_enabled() and _click_confirm_button_element(el):
            ret = True
            break

    if not ret:
        try:
            candidates = ctx.driver.find_elements(By.CSS_SELECTOR, 'button, a.btn, input[type="submit"]')
            for el in candidates:
                try:
                    text = (el.text or "").strip()
                    if text in CONFIRM_TICKET_BUTTON_TEXTS and el.is_enabled() and _click_confirm_button_element(el):
                        ret = True
                        break
                except Exception:
                    continue
        except Exception as exc:
            print("find confirm ticket button fail:", exc)

    if not ret:
        print("confirm ticket quantity button not found")
    return ret


# Automatic submits are capped per page so a rejected verification code can
# never turn into an endless submit loop.
TIXCRAFT_MAX_AUTO_CONFIRM_PER_URL = 5

# Refilling a form that keeps resetting would re-open the CAPTCHA prompt on
# every loop, so refills are capped per page as well.
TIXCRAFT_MAX_FORM_REFILL_PER_URL = 5

_tixcraft_confirm_state = {
    "url": None,
    "code": None,
    "count": 0,
    "warned": False,
    "cap_warned": False,
    "refill_count": 0,
    "refill_warned": False,
}


def _tixcraft_reset_confirm_state(url):
    state = _tixcraft_confirm_state
    if state["url"] != url:
        state["url"] = url
        state["code"] = None
        state["count"] = 0
        state["warned"] = False
        state["cap_warned"] = False
        state["refill_count"] = 0
        state["refill_warned"] = False


def _tixcraft_verify_code_value():
    """Return the current value of the verification code input (may be empty)."""
    ctx = get_context()
    try:
        el = ctx.driver.find_element(By.ID, 'TicketForm_verifyCode')
    except Exception:
        return ""
    try:
        return (el.get_attribute("value") or "").strip()
    except Exception:
        return ""


def _tixcraft_form_needs_refill(form_select):
    """True when a reloaded ticket page reset the quantity or the agreement."""
    ctx = get_context()
    try:
        selected_option = ctx.Select(form_select).first_selected_option
        selected_value = (selected_option.get_attribute("value") or "").strip()
        selected_text = (selected_option.text or "").strip()
        if selected_value in ("", "0") or selected_text in ("", "0"):
            return True
    except Exception as exc:
        print("query selected option fail")
        print(exc)
        # Unknown state: do not force a refill, which would re-open the
        # CAPTCHA prompt on every loop.
        return False

    try:
        agree = ctx.driver.find_element(By.ID, 'TicketForm_agree')
        if not agree.is_selected():
            return True
    except Exception:
        pass
    return False


def _tixcraft_maybe_press_confirm(url):
    """Press 確認張數 only while a verification code is present.

    The code may come from OCR or from the user typing it while the bot keeps
    watching the field, so a human-typed code is still submitted. The same
    (url, code) pair is never submitted twice and the number of automatic
    submits per page is capped.
    """
    ctx = get_context()
    state = _tixcraft_confirm_state

    code = _tixcraft_verify_code_value()
    if not code:
        if not state["warned"]:
            print("Tixcraft: verification code is empty, not pressing the confirm button")
            state["warned"] = True
        return False
    state["warned"] = False

    if state["code"] == code:
        return False

    if state["count"] >= TIXCRAFT_MAX_AUTO_CONFIRM_PER_URL:
        if not state["cap_warned"]:
            print(
                "Tixcraft: reached %d automatic submits on this page; waiting for manual action"
                % TIXCRAFT_MAX_AUTO_CONFIRM_PER_URL
            )
            state["cap_warned"] = True
        return False

    if not ctx.tixcraft_press_confirm_button():
        return False

    state["code"] = code
    state["count"] += 1
    print("pressed confirm ticket quantity button")
    return True


def tixcraft_ticket_main(url, is_verifyCode_editing):
    ctx = get_context()
    _tixcraft_reset_confirm_state(url)

    form_select = None
    for selector in ('.mobile-select', 'select[id^="TicketForm_ticketPrice"]', '#TicketForm select'):
        try:
            form_select = ctx.driver.find_element(By.CSS_SELECTOR, selector)
            if form_select is not None:
                break
        except Exception:
            pass

    if _tixcraft_is_ticket_page_sold_out(form_select):
        _tixcraft_go_back_to_area(url)
        return False

    if form_select is None:
        if is_page_loaded(ctx.driver):
            _tixcraft_report_unhandled_page(url, "ticket quantity <select>")
        return is_verifyCode_editing

    if is_verifyCode_editing and _tixcraft_form_needs_refill(form_select):
        state = _tixcraft_confirm_state
        if state["refill_count"] >= TIXCRAFT_MAX_FORM_REFILL_PER_URL:
            if not state["refill_warned"]:
                print(
                    "Tixcraft: the ticket form keeps resetting; waiting for manual action (url=%s)"
                    % url
                )
                state["refill_warned"] = True
            return is_verifyCode_editing

        # The page came back after a rejected submit; fill it again and allow
        # the new verification code to be submitted.
        state["refill_count"] += 1
        print("Tixcraft: ticket form was reset, refilling quantity and agreement")
        is_verifyCode_editing = False
        state["code"] = None

    if not is_verifyCode_editing:
        ctx.ticket_number_auto_fill(url, form_select)

        captcha_assist_active = ctx.captcha_assist_enabled or ctx.captcha_auto_ocr_enabled
        if captcha_assist_active:
            if not ctx._run_captcha_assist(ctx.driver):
                print("CAPTCHA assist did not fill the code; continuing with manual entry")

        try:
            if captcha_assist_active:
                # No popup: park the view on the confirm button and let the
                # operator read the code and press it.
                if not _tixcraft_focus_confirm_button():
                    print("Tixcraft: no confirm button found to focus")
            else:
                ctx.driver.execute_script(
                    'var vc = document.getElementById("TicketForm_verifyCode"); if (vc) { vc.focus(); }'
                )
            is_verifyCode_editing = True
            print("goto is_verifyCode_editing== True")
        except Exception as exc:
            print(exc)

    if ctx.auto_press_confirm_button_enabled:
        _tixcraft_maybe_press_confirm(url)

    return is_verifyCode_editing
