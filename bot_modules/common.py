"""Shared constants, parsing utilities, and common DOM navigation helpers."""

import random
import re
import time

from selenium.webdriver.common.by import By

CONST_APP_VERSION = u"MaxBot (2019.09.24-py3-sel4)"

CONST_FROM_TOP_TO_BOTTOM = u"from top to bottom"
CONST_FROM_BOTTOM_TO_TOP = u"from bottom to top"
CONST_RANDOM = u"random"
CONST_SELECT_ORDER_DEFAULT = CONST_FROM_TOP_TO_BOTTOM
CONST_SELECT_OPTIONS_DEFAULT = (
    CONST_FROM_TOP_TO_BOTTOM,
    CONST_FROM_BOTTOM_TO_TOP,
    CONST_RANDOM,
)
CONST_SELECT_OPTIONS_ARRAY = [
    CONST_FROM_TOP_TO_BOTTOM,
    CONST_FROM_BOTTOM_TO_TOP,
    CONST_RANDOM,
]

# Refresh pacing before a sale: the closer the sale, the shorter the pause
# between refreshes. "before_s" is the largest number of seconds left until
# the sale at which the tier applies, "interval_s" the minimum seconds between
# two refreshes (0 means the page must not be refreshed at all). The tightest
# tier that still covers the remaining time wins; further away than every tier
# means no refresh.
CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS = (
    {"before_s": 3600, "interval_s": 30},
    {"before_s": 600, "interval_s": 5},
    {"before_s": 60, "interval_s": 1},
    {"before_s": 10, "interval_s": 0.3},
)


def parse_target_ticket_count(ticket_number):
    try:
        n = int(str(ticket_number).strip())
        return n if n > 0 else 1
    except (TypeError, ValueError):
        return 1


def find_between(s, first, last):
    try:
        start = s.index(first) + len(first)
        end = s.index(last, start)
        return s[start:end]
    except ValueError:
        return ""


def convert_string_to_pattern(my_str, dynamic_length=True):
    my_hint_anwser_length = len(my_str)
    my_formated = ""
    if my_hint_anwser_length > 0:
        my_anwser_symbols = u"()[]<>{}-"
        for idx in range(my_hint_anwser_length):
            char = my_str[idx:idx + 1]

            if char in my_anwser_symbols:
                my_formated += (u'\\' + char)
                continue

            if re.compile(u"[A-Z]").match(char) is not None:
                my_formated += u"[A-Z]"

            if re.compile(u"[a-z]").match(char) is not None:
                my_formated += u"[a-z]"

            if re.compile(r"[\d]").match(char) is not None:
                my_formated += r"[\d]"

        if dynamic_length:
            for _ in range(10):
                my_formated = my_formated.replace(u"[A-Z][A-Z]", u"[A-Z]")
                my_formated = my_formated.replace(u"[a-z][a-z]", u"[a-z]")
                my_formated = my_formated.replace(r"[\d][\d]", r"[\d]")

            my_formated = my_formated.replace(u"[A-Z]", u"[A-Z]+")
            my_formated = my_formated.replace(u"[a-z]", u"[a-z]+")
            my_formated = my_formated.replace(r"[\d]", r"[\d]+")
    return my_formated


def get_answer_list_by_question(captcha_text_div_text):
    return_list = None
    my_answer_delimitor = ""

    tmp_text = captcha_text_div_text
    tmp_text = tmp_text.replace(u'  ', u' ')
    tmp_text = tmp_text.replace(u'：', u':')
    tmp_text = tmp_text.replace(u'*', u'*')

    # replace ex.
    tmp_text = tmp_text.replace(u'例如', u'範例')
    tmp_text = tmp_text.replace(u'如:', u'範例:')
    tmp_text = tmp_text.replace(u'舉例', u'範例')
    if u'範例' not in tmp_text:
        tmp_text = tmp_text.replace(u'例', u'範例')
    # important, maybe 例 & ex occurs at same time.
    tmp_text = tmp_text.replace(u'ex:', u'範例:')
    tmp_text = tmp_text.replace(u'Ex:', u'範例:')

    tmp_text = tmp_text.replace(u'?', u'？')
    tmp_text = tmp_text.replace(u'（', u'(')
    tmp_text = tmp_text.replace(u'）', u')')
    tmp_text = tmp_text.replace(u'。', u' ')

    my_question = ""
    my_options = ""
    my_hint = ""
    my_hint_anwser = ""
    my_anwser_formated = ""

    if u"？" in tmp_text:
        question_index = tmp_text.find(u"？")
        my_question = tmp_text[:question_index + 1]
    if u"。" in tmp_text:
        question_index = tmp_text.find(u"。")
        my_question = tmp_text[:question_index + 1]
    if len(my_question) == 0:
        my_question = tmp_text

    # get hint from quota.
    hint_list = None

    # try rule1:
    if u'(' in tmp_text and u')' in tmp_text and u'範例' in tmp_text:
        hint_list = re.findall(r'\(.*?\)', tmp_text)

    # try rule2:
    if hint_list is None:
        if u'【' in tmp_text and u'】' in tmp_text and u'範例' in tmp_text:
            hint_list = re.findall(u'【.*?】', tmp_text)

    # try rule3:
    if hint_list is not None:
        for hint in hint_list:
            if u'範例' in hint:
                my_hint = hint
                if my_hint[:1] == u'【':
                    my_hint = my_hint[1:]
                if my_hint[-1:] == u'】':
                    my_hint = my_hint[:-1]
                break
            else:
                if u'半形' in hint:
                    hint_index = tmp_text.find(hint)
                    ex_index = tmp_text.find(u"範例")
                    if ex_index > 0:
                        ex_end_index = tmp_text.find(u" ", ex_index)
                        if ex_end_index < 0:
                            ex_end_index = tmp_text.find(u"(", ex_index)
                        if ex_end_index < 0:
                            ex_end_index = tmp_text.find(u"（", ex_index)
                        if ex_end_index < 0:
                            ex_end_index = tmp_text.find(u".", ex_index)
                        if ex_end_index < 0:
                            ex_end_index = tmp_text.find(u"。", ex_index)
                        if ex_end_index >= 0:
                            my_hint = tmp_text[hint_index:ex_end_index + 1]

    # try rule4: without '(' & ')', using "*"
    if len(my_hint) == 0:
        target_symbol = u"*"
        if target_symbol in tmp_text:
            star_index = tmp_text.find(target_symbol)
            space_index = tmp_text.find(u" ", star_index + len(target_symbol))
            my_hint = tmp_text[star_index:space_index]

    # is need to merge next block
    if len(my_hint) > 0:
        target_symbol = my_hint + u" "
        if target_symbol in tmp_text:
            star_index = tmp_text.find(target_symbol)
            next_block_index = star_index + len(target_symbol)
            space_index = tmp_text.find(u" ", next_block_index)
            next_block = tmp_text[next_block_index:space_index]
            if u'範例' in next_block:
                my_hint += u' ' + next_block

    if len(my_hint) > 0:
        my_hint_anwser = my_hint[my_hint.find(u"範例") + 2:].strip()

        if u'答案' in my_hint_anwser and u'填入' in my_hint_anwser:
            fill_index = my_hint_anwser.find(u"填入")
            my_hint_anwser = my_hint_anwser[fill_index + 2:].strip()

        if my_hint_anwser[:1] == u":":
            my_hint_anwser = my_hint_anwser[1:]
        if my_hint[:1] == u"(":
            if my_hint_anwser[-1:] == u")":
                my_hint_anwser = my_hint_anwser[:-1]
        if my_hint_anwser[-1:] == u"。":
            my_hint_anwser = my_hint_anwser[:-1]

    # try rule5: n個半形英文大寫 / 小寫
    if len(my_hint) == 0:
        for target_symbol, sample_char in (
            (u"個半形英文大寫", u"A"),
            (u"個英文大寫", u"A"),
            (u"個半形英文小寫", u"a"),
            (u"個英文小寫", u"a"),
        ):
            if target_symbol in tmp_text:
                star_index = tmp_text.find(target_symbol)
                space_index = tmp_text.find(u" ", star_index)
                answer_char_count = tmp_text[star_index - 1:star_index]
                if answer_char_count.isnumeric():
                    star_index -= 1
                    my_hint_anwser = sample_char * int(answer_char_count)
                my_hint = tmp_text[star_index:space_index]

    if len(my_hint) > 0:
        my_anwser_formated = convert_string_to_pattern(my_hint_anwser)

    # try rule6: n個英數半形字 / n個半形
    for target_symbol in (u"個英數半形字", u"個半形"):
        if len(my_hint) == 0 and target_symbol in tmp_text:
            star_index = tmp_text.find(target_symbol)
            space_index = tmp_text.find(u" ", star_index)
            answer_char_count = tmp_text[star_index - 1:star_index]
            if answer_char_count.isnumeric():
                star_index -= 1
                my_anwser_formated = r'[A-Za-z\d]' * int(answer_char_count)
            my_hint = tmp_text[star_index:space_index]

    my_options = tmp_text
    my_options = my_options.replace(my_question, u"")
    my_options = my_options.replace(my_hint, u"")

    # try rule7:
    if len(my_hint) > 0:
        tmp_text_org = captcha_text_div_text
        if u'範例:' in tmp_text:
            tmp_text_org = tmp_text_org.replace(u'Ex:', 'ex:')
            target_symbol = u"ex:"
            if target_symbol in tmp_text_org:
                star_index = tmp_text_org.find(target_symbol)
                my_options = tmp_text_org[star_index - 1:]

    if len(my_anwser_formated) > 0:
        allow_delimitor_symbols = ")].: }"
        pattern = re.compile(my_anwser_formated)
        search_result = pattern.search(my_options)
        if search_result is not None:
            (_span_start, span_end) = search_result.span()
            maybe_delimitor = ""
            if len(my_options) > (span_end + 1) + 1:
                maybe_delimitor = my_options[span_end:span_end + 1]
            if len(maybe_delimitor) > 0 and maybe_delimitor in allow_delimitor_symbols:
                my_answer_delimitor = maybe_delimitor

    if len(my_anwser_formated) > 0:
        new_pattern = my_anwser_formated
        if len(my_answer_delimitor) > 0:
            new_pattern = my_anwser_formated + u'\\' + my_answer_delimitor
        return_list = re.findall(new_pattern, my_options)

        if return_list is not None and len(return_list) == 1:
            return_list = re.findall(my_anwser_formated, my_options)

    # try rule8:
    if return_list is None:
        tmp_text = captcha_text_div_text
        tmp_text = tmp_text.replace(u'?', u' ')
        tmp_text = tmp_text.replace(u'？', u' ')
        tmp_text = tmp_text.replace(u'。', u' ')

        delimitor_symbols_left = [u"(", u"[", u"{", " ", " ", " ", " "]
        delimitor_symbols_right = [u")", u"]", u"}", ":", ".", ")", "-"]
        for symbol_left, symbol_right in zip(delimitor_symbols_left, delimitor_symbols_right):
            if symbol_left in tmp_text and symbol_right in tmp_text and u'半形' in tmp_text:
                hint_list = re.findall(u'\\' + symbol_left + u'[\\w]+\\' + symbol_right, tmp_text)
                if hint_list is not None and len(hint_list) > 1:
                    return_list = []
                    my_answer_delimitor = symbol_right
                    for options in hint_list:
                        if len(options) > 2:
                            my_anwser = options[1:-1]
                            if len(my_anwser) > 0:
                                return_list.append(my_anwser)
            if return_list is not None:
                break

    return return_list, my_answer_delimitor


def _select_target_index(items_len, mode):
    if items_len <= 0:
        return -1
    if mode == CONST_FROM_BOTTOM_TO_TOP:
        return items_len - 1
    if mode == CONST_RANDOM:
        return random.randint(0, items_len - 1)
    return 0


def _parse_keywords(keyword_str):
    if not keyword_str:
        return []
    # Split on delimiters (comma/semicolon, ASCII or full-width) while preserving
    # thousands-separator commas inside numbers such as "$3,800".
    parts = re.split(r'(?<!\d),|,(?!\d{3}(?:\D|$))|[，;；]+', str(keyword_str))
    return [part.strip() for part in parts if part.strip()]


def _normalize_kktix_match_text(text):
    if not text:
        return ""
    # Normalize case and remove thousands-separator commas inside numbers so
    # "$3800", "$3,800", and "TWD$3,800" all match consistently.
    normalized = re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', str(text))
    return normalized.casefold()


def _kktix_parse_positive_int(value):
    try:
        num = int(str(value).strip())
        return num if num > 0 else 0
    except Exception:
        return 0


def _is_driver_closed_error(exc):
    msg = (str(exc) or repr(exc)).lower()
    closed_markers = (
        'chrome not reachable',
        'invalid session id',
        'disconnected',
        'not connected to devtools',
        'failed to decode response from marionette',
        'browsing context has been discarded',
        'target window already closed',
    )
    return any(marker in msg for marker in closed_markers)


def _is_blank_page(current_url):
    if current_url is None:
        return True
    return str(current_url).strip().lower() in ("", "about:blank", "data:,")


def is_page_loaded(drv):
    try:
        return drv.execute_script("return document.readyState;") == "complete"
    except Exception:
        return False


def page_has_any_text(drv, markers, case_insensitive=False):
    try:
        body_text = drv.execute_script(
            "return document.body ? (document.body.innerText || '') : '';"
        ) or ""
    except Exception:
        return False
    text = body_text.strip()
    if not text:
        return False
    if case_insensitive:
        text = text.lower()
    return any(marker in text for marker in markers)


def click_matching_control(drv, texts, css_selector="a, button, input[type='button'], input[type='submit']", case_insensitive=False):
    try:
        controls = drv.find_elements(By.CSS_SELECTOR, css_selector)
        for el in controls:
            try:
                if not (el.is_displayed() and el.is_enabled()):
                    continue
                label = (el.text or el.get_attribute("value") or "").strip()
                check_label = label.lower() if case_insensitive else label
                if check_label and any(txt in check_label for txt in texts):
                    el.click()
                    return label
            except Exception:
                continue
    except Exception:
        pass
    return None


def navigate_back_and_refresh(drv, refresh_url_markers=(), before_url="", log_prefix=""):
    if not before_url:
        try:
            before_url = drv.current_url
        except Exception:
            before_url = ""

    try:
        drv.back()
        if log_prefix:
            print("%s navigated back to previous page" % log_prefix)
        time.sleep(0.2)
        try:
            after_url = drv.current_url
            if after_url and after_url != before_url and any(m in after_url for m in refresh_url_markers):
                drv.refresh()
        except Exception:
            pass
        return True
    except Exception as exc:
        if log_prefix:
            print("%s failed to navigate back: %s" % (log_prefix, exc))
        return False
