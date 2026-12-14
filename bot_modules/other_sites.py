"""FamiTicket, Urbtix, Cityline, and Facebook login helpers."""

import time
from urllib.parse import parse_qs, urlparse

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from bot_modules.common import (
    CONST_FROM_TOP_TO_BOTTOM,
    _select_target_index,
)
from bot_modules.runtime import get_context


def fami_date_auto_select(url):
    ctx = get_context()
    try:
        date_list = ctx.driver.find_elements(
            By.CSS_SELECTOR,
            '#game_page > table > tbody > tr:nth-child(4) > td > table > tbody > tr',
        )
    except Exception:
        return

    if not date_list:
        return

    if len(ctx.date_keyword) == 0:
        el = None
        ordered = date_list if ctx.date_auto_select_mode == CONST_FROM_TOP_TO_BOTTOM else reversed(date_list)
        for row in ordered:
            try:
                if not row.is_enabled():
                    continue
            except Exception:
                continue

            try:
                row_text = row.text
            except Exception:
                break

            if len(row_text) > 0 and "/" in row_text:
                try:
                    el = row.find_element(By.TAG_NAME, 'img')
                    if el is not None:
                        break
                except Exception:
                    print("find date image button fail")

        if el is not None:
            try:
                el.click()
            except Exception:
                pass
    else:
        for row in date_list:
            try:
                row_text = row.text
            except Exception:
                print("get text fail")
                break

            if len(row_text) > 0 and ctx.date_keyword in row_text:
                try:
                    el = row.find_element(By.TAG_NAME, 'img')
                except Exception:
                    el = None
                    print("find date image button fail")

                if el is not None:
                    try:
                        el.click()
                    except Exception:
                        print("try to click date image button fail")
                break


def fami_area_auto_select(url):
    ctx = get_context()
    ret = False
    areas = None

    try:
        my_css_selector = (
            "#game_page > table > tbody > tr:nth-child(4) > td > table:nth-child(5) > tbody > tr > "
            "td:nth-child(1) > table > tbody > tr:nth-child(2) > td:nth-child(2) > table > tbody > "
            "tr:nth-child(2) > td > table > tbody > tr"
        )
        area_list = ctx.driver.find_elements(By.CSS_SELECTOR, my_css_selector)
        if area_list:
            ret = True
            if len(ctx.area_keyword) == 0:
                areas = area_list
            else:
                areas = []
                for row in area_list:
                    try:
                        if not row.is_enabled():
                            continue
                    except Exception:
                        continue
                    try:
                        row_text = row.text
                    except Exception:
                        print("get text fail")
                        break
                    if len(row_text) > 0 and ctx.area_keyword in row_text:
                        areas.append(row)
    except Exception:
        print("find #game_page date list fail")

    if areas:
        idx = _select_target_index(len(areas), ctx.area_auto_select_mode)
        if idx >= 0:
            try:
                areas[idx].click()
            except Exception as exc:
                print("click area a link fail")
                print(exc)

    return ret


def fami_ticket_number_auto_select(url):
    ctx = get_context()
    ret = False
    is_assign_ticket_number = False

    try:
        ticket_number_div = ctx.driver.find_element(
            By.CSS_SELECTOR,
            '#Form_price > table > tbody > tr:nth-child(4) > td > table:nth-child(5) > tbody > '
            'tr:nth-child(2) > td > table > tbody > tr:nth-child(3) > td:nth-child(4) > span',
        )
        if ticket_number_div is not None:
            try:
                el = ticket_number_div.find_element(By.TAG_NAME, "select")
                if el is not None:
                    ret = True
                    ticket_number_select = ctx.Select(el)
                    if ticket_number_select is not None:
                        try:
                            if ticket_number_select.first_selected_option.text == "0":
                                ticket_number_select.select_by_visible_text(ctx.ticket_number)
                                is_assign_ticket_number = True
                        except Exception:
                            try:
                                ticket_number_select.select_by_visible_text(ctx.ticket_number)
                                is_assign_ticket_number = True
                            except Exception:
                                try:
                                    ticket_number_select.select_by_visible_text("1")
                                    is_assign_ticket_number = True
                                except Exception:
                                    print("select_by_visible_text 1 fail")
            except Exception:
                pass
    except Exception:
        pass

    time.sleep(0.3)

    if is_assign_ticket_number:
        try:
            wait = WebDriverWait(ctx.driver, 5)
            btn_auto_hyperlink_div = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, '#chose_seat_btn_auto > a'))
            )
            if btn_auto_hyperlink_div is not None:
                btn_auto_hyperlink_div.click()
        except Exception as exc:
            print("find #chose_seat_btn_auto fail")
            print(exc)

    return ret


def fami_activity(url):
    ctx = get_context()
    parsed_url = urlparse(url)
    qstr = parse_qs(parsed_url.query)
    code = qstr['code'][0] if qstr.get('code') else None

    try:
        fami_start_to_buy_button = ctx.driver.find_element(By.ID, 'under_img_order_buy')
        if fami_start_to_buy_button is not None and fami_start_to_buy_button.is_enabled() and code:
            js = (
                'function testajax2(section_id,game_id,activitycode){ '
                '$.ajax({ type: "POST", url: "FWT/FWT0000.aspx", '
                'data: { activitycode: activitycode, game_id: game_id }, '
                'success: function(msg){ '
                'var index=msg.indexOf("$(\'#img_order_buy\').click(function() {alert("); '
                'if(index==-1) $(\'#img_order_buy\').click(); else location.reload(); '
                '} }); } '
                'testajax2("","","' + code + '");'
            )
            try:
                ctx.driver.execute_script(js)
            except Exception as exc:
                print("javascript Exception:")
                print(exc)
    except Exception:
        pass

    if not fami_ticket_number_auto_select(url):
        if ctx.area_auto_select_enable:
            if not fami_area_auto_select(url):
                if ctx.date_auto_select_enable:
                    fami_date_auto_select(url)


def urbtix_ticket_number_auto_select(url):
    ctx = get_context()
    ret = False
    is_assign_ticket_number = False

    try:
        el = ctx.driver.find_element(By.CSS_SELECTOR, 'select.chzn-select')
        if el is not None:
            ret = True
            ticket_number_select = ctx.Select(el)
            if ticket_number_select is not None:
                try:
                    if ticket_number_select.first_selected_option.text == "0":
                        ticket_number_select.select_by_visible_text(ctx.ticket_number)
                        is_assign_ticket_number = True
                except Exception as exc:
                    print("select_by_visible_text ticket_number fail")
                    print(exc)
                    try:
                        ticket_number_select.select_by_visible_text(ctx.ticket_number)
                        is_assign_ticket_number = True
                    except Exception as exc2:
                        print("select_by_visible_text ticket_number fail...2")
                        print(exc2)
                        try:
                            ticket_number_select.select_by_visible_text("1")
                            is_assign_ticket_number = True
                        except Exception:
                            print("select_by_visible_text 1 fail")
    except Exception as exc:
        print("find ticket_number select fail")
        print(exc)

    return ret, is_assign_ticket_number


def urbtix_area_auto_select(url):
    ctx = get_context()
    ret = False
    areas = None

    try:
        area_list = ctx.driver.find_elements(By.CSS_SELECTOR, "#ticket-price-tbl > tbody > tr")
        if area_list:
            ret = True
            if len(ctx.kktix_area_keyword) == 0:
                areas = area_list
            else:
                areas = []
                for row in area_list:
                    try:
                        if not row.is_enabled():
                            continue
                    except Exception:
                        continue
                    try:
                        row_text = row.text
                    except Exception:
                        print("get text fail")
                        break
                    if len(row_text) > 0 and ctx.kktix_area_keyword in row_text:
                        areas.append(row)
    except Exception as exc:
        print("find #ticket-price-tbl date list fail")
        print(exc)

    if areas:
        target_row_index = _select_target_index(len(areas), ctx.kktix_area_auto_select_mode)
        area = areas[target_row_index]
        try:
            el = area.find_element(By.CSS_SELECTOR, "input.pricezone-radio-input")
            if el is not None and el.is_enabled():
                if not el.is_selected():
                    el.click()
                ret = True
        except Exception as exc:
            print("click area radio a link fail")
            print(exc)

    return ret


def urbtix_next_button_press(url):
    ctx = get_context()
    ret = False
    try:
        el = ctx.driver.find_element(By.CSS_SELECTOR, '#express-purchase-btn > div > span')
        if el is not None:
            ret = True
            print("bingo, found next button")
            if el.is_enabled():
                el.click()
                ret = True
    except Exception as exc:
        print("find next button fail")
        print(exc)
    return ret


def urbtix_performance(url):
    ctx = get_context()
    if ctx.auto_fill_ticket_number and len(ctx.kktix_area_keyword) > 0:
        urbtix_area_auto_select(url)

    _, is_assign_ticket_number = urbtix_ticket_number_auto_select(url)
    if ctx.auto_press_next_step_button and is_assign_ticket_number:
        urbtix_next_button_press(url)


def cityline_area_auto_select(url):
    ctx = get_context()
    ret = False
    areas = None

    try:
        area_list = ctx.driver.find_elements(By.CSS_SELECTOR, "tr.menubar_text ~ tr")
        if area_list:
            ret = True
            if len(ctx.kktix_area_keyword) == 0:
                areas = area_list
            else:
                areas = []
                for row in area_list:
                    try:
                        if not row.is_enabled():
                            continue
                    except Exception:
                        continue
                    try:
                        row_text = row.text
                    except Exception:
                        print("get text fail")
                        break
                    if len(row_text) > 0 and ctx.kktix_area_keyword in row_text:
                        areas.append(row)
        else:
            print("not found area tr")
    except Exception as exc:
        print("find #ticket-price-tbl date list fail")
        print(exc)

    if areas:
        target_row_index = _select_target_index(len(areas), ctx.kktix_area_auto_select_mode)
        area = areas[target_row_index]
        try:
            el = area.find_element(By.CSS_SELECTOR, "input[type=radio]")
            if el is not None and el.is_enabled():
                if not el.is_selected():
                    el.click()
                ret = True
        except Exception as exc:
            print("click area radio a link fail")
            print(exc)

    return ret


def cityline_area_selected_text(url):
    ctx = get_context()
    ret = None
    try:
        area_list = ctx.driver.find_elements(By.CSS_SELECTOR, "tr.menubar_text ~ tr")
        if area_list:
            for row in area_list:
                try:
                    if not row.is_enabled():
                        continue
                except Exception:
                    continue
                try:
                    row_text = row.text
                except Exception:
                    print("get text fail")
                    break
                if len(row_text) > 0:
                    try:
                        el = row.find_element(By.CSS_SELECTOR, "input[type=radio]")
                        if el is not None and el.is_enabled() and el.is_selected():
                            ret = row_text
                            break
                    except Exception as exc:
                        print(exc)
    except Exception as exc:
        print(exc)
    return ret


def cityline_ticket_number_auto_select(url):
    ctx = get_context()
    ret = False
    is_assign_ticket_number = False

    try:
        el = ctx.driver.find_element(By.CSS_SELECTOR, 'td.tix_type_select > div.chzn-container > a > span')
        if el is not None and el.is_enabled():
            ret = True
            if el.text == "0":
                el.click()
                time.sleep(0.3)

            el_options = ctx.driver.find_element(
                By.CSS_SELECTOR,
                'td.tix_type_select > div.chzn-container > div.chzn-drop',
            )
            if el_options is not None and el_options.is_enabled():
                el_options_li = ctx.driver.find_elements(
                    By.CSS_SELECTOR,
                    'td.tix_type_select > div.chzn-container > div.chzn-drop > ul > li',
                )
                for row in el_options_li:
                    if row is not None and row.is_enabled() and row.text == ctx.ticket_number:
                        print("row_text clicked:", row.text)
                        row.click()
                        is_assign_ticket_number = True
                        break
    except Exception:
        pass

    return ret, is_assign_ticket_number


def cityline_next_button_press(url):
    ctx = get_context()
    ret = False
    try:
        time.sleep(0.2)
        el = ctx.driver.find_element(By.CSS_SELECTOR, '#expressPurchaseButton')
        if el is not None:
            ret = True
            print("bingo, found next button")
            if el.is_enabled():
                el.click()
                ret = True
    except Exception as exc:
        print("find next button fail")
        print(exc)
    return ret


def cityline_event(url):
    ctx = get_context()
    is_non_member_displayed = False
    try:
        el_non_member = ctx.driver.find_element(By.ID, 'buyBtWalkIn')
        if el_non_member is not None and el_non_member.is_enabled():
            is_non_member_displayed = True
    except Exception:
        pass

    try:
        el = ctx.driver.find_element(By.ID, 'buyBt')
        if el is not None and el.is_enabled() and not is_non_member_displayed:
            el.click()
    except Exception:
        pass
    return False


def cityline_captcha_auto_focus(url):
    ctx = get_context()
    ret = False
    try:
        el = ctx.driver.find_element(By.CSS_SELECTOR, 'input[name=verify]')
        if el is not None:
            if el.is_enabled():
                inputed_text = el.get_attribute('value')
                if inputed_text is not None and len(inputed_text) == 0:
                    el.click()
                    ret = True
        else:
            print("element is None")
    except Exception as exc:
        print("find verify text fail")
        print(exc)

    if ret:
        try:
            el = ctx.driver.find_element(By.CSS_SELECTOR, '#captchaImage')
            if el is not None and el.is_enabled() and el.get_attribute('width') != 200:
                ctx.driver.execute_script('document.getElementById("captchaImage").width=200;')
        except Exception as exc:
            print("excute script resize fail")
            print(exc)

    return ret


def cityline_performance(url):
    ctx = get_context()
    if "performance.do;" in url:
        cityline_captcha_auto_focus(url)

    if "?cid=" in url:
        if ctx.auto_fill_ticket_number and len(ctx.kktix_area_keyword) > 0:
            cityline_area_auto_select(url)

        _, is_assign_ticket_number = cityline_ticket_number_auto_select(url)
        if ctx.auto_press_next_step_button and is_assign_ticket_number:
            selected_text = cityline_area_selected_text(url)
            if selected_text is not None and ctx.kktix_area_keyword in selected_text:
                for _ in range(3):
                    if cityline_next_button_press(url):
                        break


def facebook_login(url):
    ctx = get_context()
    ret = False
    try:
        el = ctx.driver.find_element(By.CSS_SELECTOR, '#email')
        if el is not None:
            ret = True
            if el.is_enabled():
                inputed_text = el.get_attribute('value')
                if len(inputed_text) == 0:
                    el.send_keys(ctx.facebook_account)
                    ret = True
    except Exception:
        pass
    return ret
