#!/usr/bin/env python3
# encoding=utf-8
import datetime
import http.server
import json
import os
import socketserver
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

import chrome_tixcraft as bot
import settings


class MockTicketingHandler(http.server.BaseHTTPRequestHandler):
    refresh_hits = 0
    _sale_times = {}

    def _fixed_sale_time(self, key, delta):
        # A real page advertises one fixed sale time; keeping it stable across
        # refreshes is what lets the refresh schedule be observed.
        if key not in MockTicketingHandler._sale_times:
            MockTicketingHandler._sale_times[key] = (
                datetime.datetime.now() + delta
            ).strftime("%Y/%m/%d %H:%M:%S")
        return MockTicketingHandler._sale_times[key]

    def log_message(self, format, *args):
        # Silence HTTP request logs during tests.
        pass

    def _send_html(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/activity/detail/26_demo":
            self._send_html("<html><body><h1>Event Detail</h1></body></html>")
            return

        if path == "/activity/game/26_demo":
            self._send_html(
                """
                <html><body>
                  <div id="gameList">
                    <table>
                      <tbody>
                        <tr>
                          <td>2026/12/01 (Tue)</td>
                          <td><button class="btn-next" onclick="window.location='/ticket/area/26_demo/1'">Buy 1</button></td>
                        </tr>
                        <tr>
                          <td>2026/12/02 (Wed)</td>
                          <td><button class="btn-next" onclick="window.location='/ticket/area/26_demo/2'">Buy 2</button></td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/activity/game/26_modern":
            self._send_html(
                """
                <html><body>
                  <header>
                    <button class="search-btn" data-href="/activity" onclick="window.location=this.getAttribute('data-href')"></button>
                  </header>
                  <div id="gameList">
                    <div class="table-wrap">
                      <table>
                        <tbody>
                          <tr>
                            <td>2026/12/10 VIP</td>
                            <td><button class="btn btn-primary" data-href="/ticket/area/26_modern/10" onclick="window.location=this.getAttribute('data-href')">Find tickets</button></td>
                          </tr>
                          <tr>
                            <td>2026/12/11 Regular</td>
                            <td><button class="btn btn-primary" data-href="/ticket/area/26_modern/11" onclick="window.location=this.getAttribute('data-href')">Find tickets</button></td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/activity/game/26_presale":
            MockTicketingHandler.refresh_hits += 1
            sale_time = self._fixed_sale_time("far", datetime.timedelta(hours=2))
            self._send_html(
                "<html><body><div id='gameList'><p>售票時間：" + sale_time + "</p></div></body></html>"
            )
            return

        if path == "/activity/game/26_presale_soon":
            MockTicketingHandler.refresh_hits += 1
            sale_time = self._fixed_sale_time("soon", datetime.timedelta(seconds=30))
            self._send_html(
                "<html><body><div id='gameList'><p>售票時間：" + sale_time + "</p></div></body></html>"
            )
            return

        if path == "/activity/game/26_presale_past":
            MockTicketingHandler.refresh_hits += 1
            sale_time = self._fixed_sale_time("past", -datetime.timedelta(minutes=5))
            self._send_html(
                "<html><body><div id='gameList'><p>售票時間：" + sale_time + "</p></div></body></html>"
            )
            return

        if path == "/activity/game/26_no_sale_label":
            MockTicketingHandler.refresh_hits += 1
            self._send_html(
                "<html><body><div id='gameList'><p>目前無場次資訊</p></div></body></html>"
            )
            return

        if path == "/ticket/area/26_nozone":
            MockTicketingHandler.refresh_hits += 1
            self._send_html("<html><body><p>請選擇選位方式</p></body></html>")
            return

        if path == "/ticket/ticket/26_demo/no_select":
            self._send_html("<html><body><p>請先選擇座位</p></body></html>")
            return

        if path == "/ticket/ticket/26_demo/placeholder":
            self._send_html(
                """
                <html><body>
                  <form id="TicketForm">
                    <select class="mobile-select" id="TicketForm_ticketPrice_03">
                      <option value="" selected>請選擇</option>
                    </select>
                  </form>
                </body></html>
                """
            )
            return

        if path.startswith("/ticket/area/26_demo/"):
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul class="area-list">
                      <li><a href="/ticket/ticket/26_demo/a1">A1 Zone $3800</a></li>
                      <li><a href="/ticket/ticket/26_demo/b1">B1 Zone $2800</a></li>
                      <li><a href="/ticket/ticket/26_demo/b2">B2 Zone $2800</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_refresh":
            MockTicketingHandler.refresh_hits += 1
            self._send_html(
                """
                <html><body>
                  <div class="area-list">
                    <a href="/ticket/ticket/26_demo/c1">C1 Zone $1800</a>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_comma":
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul class="area-list">
                      <li><a href="/ticket/ticket/26_demo/a1">A1 Zone $3,880</a></li>
                      <li><a href="/ticket/ticket/26_demo/b1">B1 Zone $2,800</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_left1":
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul class="area-list">
                      <li><a href="/ticket/ticket/26_demo/a1">2F站區GA $3880 剩餘 1</a></li>
                      <li><a href="/ticket/ticket/26_demo/b1">1F搖滾區 $7980 剩餘 5</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_seatmode":
            self._send_html(
                """
                <html><body>
                  <div class="seat-mode">
                    <button id="self_seat" type="button" onclick="document.body.setAttribute('data-seat-mode','self')">自行選位</button>
                    <button id="computer_seat" type="button" onclick="var n=parseInt(document.body.getAttribute('data-seat-clicks')||'0',10)+1; document.body.setAttribute('data-seat-clicks', String(n)); document.body.setAttribute('data-seat-mode','computer');">電腦配位</button>
                  </div>
                  <div class="zone">
                    <a href="/ticket/ticket/26_demo/a1">A1 Zone $3800</a>
                  </div>
                </body></html>
                """
            )
            return

        if path.startswith("/ticket/area/26_modern/"):
            self._send_html("<html><body><div class='area-list'><a href='/ticket/ticket/26_modern/1'>Floor $4800</a></div></body></html>")
            return

        if path == "/ticket/ticket/26_demo/a1":
            self._send_html(
                """
                <html><body>
                  <form id="TicketForm">
                    <select class="mobile-select" id="TicketForm_ticketPrice_01">
                      <option value="0" selected>0</option>
                      <option value="1">1</option>
                      <option value="2">2</option>
                      <option value="3">3</option>
                    </select>
                    <input type="checkbox" id="TicketForm_agree" />
                    <input type="text" id="TicketForm_verifyCode" />
                    <button id="TicketForm_submit" type="button" onclick="var n=parseInt(document.body.getAttribute('data-confirmed')||'0',10)+1; document.body.setAttribute('data-confirmed', String(n));">確認張數</button>
                  </form>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_demo/tall":
            # The form sits below a long event description, as on the live
            # site, so the page has to scroll to reach it.
            self._send_html(
                """
                <html><body style="margin:0">
                  <div style="height:1800px">event description</div>
                  <form id="TicketForm">
                    <select class="mobile-select" id="TicketForm_ticketPrice_01">
                      <option value="0" selected>0</option>
                      <option value="1">1</option>
                      <option value="2">2</option>
                    </select>
                    <input type="checkbox" id="TicketForm_agree" />
                    <input type="text" id="TicketForm_verifyCode" />
                    <button id="TicketForm_submit" type="button" onclick="var n=parseInt(document.body.getAttribute('data-confirmed')||'0',10)+1; document.body.setAttribute('data-confirmed', String(n));">確認張數</button>
                  </form>
                  <div style="height:1800px"></div>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_demo/tall_no_form_id":
            # Same layout, but the form has no #TicketForm id, so the confirm
            # button can only be found by its label.
            self._send_html(
                """
                <html><body style="margin:0">
                  <div style="height:1800px">event description</div>
                  <form id="ticket-form">
                    <select class="mobile-select" id="TicketForm_ticketPrice_01">
                      <option value="0" selected>0</option>
                      <option value="1">1</option>
                      <option value="2">2</option>
                    </select>
                    <input type="checkbox" id="TicketForm_agree" />
                    <input type="text" id="TicketForm_verifyCode" />
                    <button class="btn btn-primary" type="button" onclick="var n=parseInt(document.body.getAttribute('data-confirmed')||'0',10)+1; document.body.setAttribute('data-confirmed', String(n));">確認張數</button>
                  </form>
                  <div style="height:1800px"></div>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_demo/limited":
            self._send_html(
                """
                <html><body>
                  <form id="TicketForm">
                    <select id="TicketForm_ticketPrice_02">
                      <option value="0" selected>0</option>
                      <option value="1">1</option>
                    </select>
                    <input type="checkbox" id="TicketForm_agree" checked />
                    <input type="text" id="TicketForm_verifyCode" />
                  </form>
                </body></html>
                """
            )
            return

        if path.startswith("/ticket/order/"):
            self._send_html("<html><body><h1>訂單確認</h1></body></html>")
            return

        if path == "/ticket/area/26_stuck_click":
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul class="area-list">
                      <li><a id="area_stuck" onclick="if (!event.isTrusted) { window.location='/ticket/ticket/26_demo/a1'; }">A1 Zone $3800 剩餘 5</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_dead_click":
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul class="area-list">
                      <li><a id="area_dead" onclick="var n=parseInt(document.body.getAttribute('data-clicks')||'0',10)+1; document.body.setAttribute('data-clicks', String(n));">A1 Zone $3800 剩餘 5</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_variants":
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <ul>
                      <li><a href="/ticket/ticket/26_demo/s1">搖滾A區 4800 已售完</a></li>
                      <li><a class="soldout" href="/ticket/ticket/26_demo/s2">搖滾B區 4800 熱賣中</a></li>
                      <li><a style="display:none" href="/ticket/ticket/26_demo/s3">隱藏區 4800</a></li>
                      <li><a href="/ticket/ticket/26_demo/one">特區C 3800 剩餘 1</a></li>
                      <li><a href="/ticket/ticket/26_demo/ok">特區D 3800 剩餘 5</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/area/26_multi":
            # Two price zones; the price is only on the zone label.
            self._send_html(
                """
                <html><body>
                  <div class="zone">
                    <div class="zone-label">3880 區</div>
                    <ul class="area-list">
                      <li><a id="m_a" href="/ticket/ticket/26_multi/a">A區 剩餘 2</a></li>
                      <li><a id="m_b" href="/ticket/ticket/26_multi/b">B區 熱賣中</a></li>
                      <li><a id="m_c" href="/ticket/ticket/26_multi/c">C區 剩餘 18</a></li>
                      <li><a id="m_d" href="/ticket/ticket/26_multi/d">D區 剩餘 1</a></li>
                    </ul>
                    <div class="zone-label">2880 區</div>
                    <ul class="area-list">
                      <li><a id="m_e" href="/ticket/ticket/26_multi/e">E區 熱賣中</a></li>
                    </ul>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_multi/b":
            # Looked available on the area page, but nothing is left here.
            self._send_html(
                """
                <html><body>
                  <form id="TicketForm">
                    <select id="TicketForm_ticketPrice_01">
                      <option value="0" selected>0</option>
                    </select>
                  </form>
                  <a href="/ticket/area/26_multi">重新選擇區域</a>
                </body></html>
                """
            )
            return

        if path.startswith("/ticket/ticket/26_multi/"):
            self._send_html("<html><body><h1>ticket page</h1></body></html>")
            return

        if path == "/ticket/ticket/26_demo/zero_select":
            self._send_html(
                """
                <html><body>
                  <form id="TicketForm">
                    <select id="TicketForm_ticketPrice_01">
                      <option value="0" selected>0</option>
                    </select>
                  </form>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_demo/soldout_link":
            self._send_html(
                """
                <html><body>
                  <div class="alert">此區域票券已售完</div>
                  <a href="/ticket/area/26_demo/1">重新選擇區域</a>
                </body></html>
                """
            )
            return

        if path == "/ticket/ticket/26_demo/soldout_nolink":
            self._send_html(
                """
                <html><body>
                  <div class="alert">目前無座位，已售完</div>
                </body></html>
                """
            )
            return

        if path == "/fami":
            self._send_html(
                """
                <html><body>
                  <div id="game_page">
                    <table><tbody>
                      <tr><td>h1</td></tr>
                      <tr><td>h2</td></tr>
                      <tr><td>h3</td></tr>
                      <tr><td>
                        <table><tbody>
                          <tr><td>2026/12/01</td><td><img id="d1" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=" onclick="document.body.setAttribute('data-clicked','d1')" /></td></tr>
                          <tr><td>2026/12/02</td><td><img id="d2" src="data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=" onclick="document.body.setAttribute('data-clicked','d2')" /></td></tr>
                        </tbody></table>
                      </td></tr>
                    </tbody></table>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/urbtix":
            self._send_html(
                """
                <html><body>
                  <table id="ticket-price-tbl">
                    <tbody>
                      <tr><td>Zone A</td><td><input type="radio" name="pz" class="pricezone-radio-input" value="A" /></td></tr>
                      <tr><td>Zone B</td><td><input type="radio" name="pz" class="pricezone-radio-input" value="B" /></td></tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/cityline":
            self._send_html(
                """
                <html><body>
                  <table>
                    <tbody>
                      <tr class="menubar_text"><td>Header</td></tr>
                      <tr><td>Price 1</td><td><input type="radio" name="cl" value="1" /></td></tr>
                      <tr><td>Price 2</td><td><input type="radio" name="cl" value="2" /></td></tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/events/demo-concert":
            self._send_html(
                """
                <html><body>
                  <h1>Demo Concert</h1>
                  <a class="btn-point" href="/events/demo-concert/registrations/new">下一步</a>
                </body></html>
                """
            )
            return

        if path == "/events/demo-concert/registrations/new":
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div>
                      <div class="ticket-unit display-table-row">
                        <span>VIP 身障區 $3800</span>
                        <input id="qty_vip_disabled" type="text" value="0" />
                      </div>
                      <div class="ticket-unit display-table-row">
                        <span>VIP 搖滾區 $3800</span>
                        <input id="qty_vip" type="text" value="0" oninput="window._inputFired = true;" onchange="window._changeFired = true; document.getElementById('next_btn').disabled = false;" />
                      </div>
                      <div class="ticket-unit display-table-row">
                        <span>看台區 $2800</span>
                        <input id="qty_stand" type="text" value="0" onchange="document.getElementById('next_btn').disabled = false;" />
                      </div>
                      <input type="checkbox" id="person_agree_terms" />
                      <div class="form-actions">
                        <button id="next_btn" class="btn-primary" disabled onclick="window.location='/events/demo-concert/registrations/confirm'">下一步</button>
                      </div>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/demo-concert/registrations/confirm":
            self._send_html("<html><body><h1>Confirm Order</h1></body></html>")
            return

        if path == "/events/kktix-soldout/registrations/new":
            MockTicketingHandler.refresh_hits += 1
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div>
                      <div class="ticket-unit display-table-row">
                        <span>VIP $3800 已售完</span>
                      </div>
                      <input type="checkbox" id="person_agree_terms" />
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/kktix-plus/registrations/new":
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div>
                      <div class="ticket-unit display-table-row">
                        <span>搖滾區 $2800</span>
                        <input id="qty_plus" type="text" value="0" readonly />
                        <button type="button" class="btn-default plus" onclick="var el=document.getElementById('qty_plus'); el.value = String(parseInt(el.value || '0', 10) + 1);">+</button>
                      </div>
                      <input type="checkbox" id="person_agree_terms" />
                      <div class="form-actions">
                        <button id="next_btn" class="btn-primary" onclick="document.body.setAttribute('data-next','clicked')">下一步</button>
                      </div>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/kktix-verify/registrations/new":
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div>
                      <div class="ticket-unit display-table-row">
                        <span>一般票 $1800</span>
                        <input id="qty_verify" type="text" value="0" />
                      </div>
                      <input type="checkbox" id="person_agree_terms" />
                      <div class="custom-captcha-inner">
                        <p>請輸入主辦方指定問題答案</p>
                        <input id="custom_captcha_input" type="text" value="" />
                      </div>
                      <div class="form-actions">
                        <button id="next_btn" class="btn-primary" onclick="document.body.setAttribute('data-next','clicked')">下一步</button>
                      </div>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/kktix-comma-hidden/registrations/new":
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div class="ticket-unit display-table-row" style="display:none;">
                      <span>VIP 隱藏票 TWD$3,800</span>
                      <input id="qty_hidden" type="text" value="0" />
                    </div>
                    <div class="ticket-unit display-table-row">
                      <span>VIP 搖滾區 TWD$3,800</span>
                      <input id="qty_visible" type="text" value="0" />
                    </div>
                    <input type="checkbox" id="person_agree_terms" />
                    <div class="form-actions">
                      <button id="btn_hidden" class="btn-primary" style="display:none;" disabled>自行選位</button>
                      <button id="btn_visible" class="btn-primary" onclick="window._clicks=(window._clicks||0)+1; document.body.setAttribute('data-next','visible_clicked');">電腦配位</button>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/kktix-only-excluded/registrations/new":
            MockTicketingHandler.refresh_hits += 1
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div class="ticket-unit display-table-row">
                      <span>身障票 TWD$1,800</span>
                      <input id="qty_ex" type="text" value="0" />
                    </div>
                    <input type="checkbox" id="person_agree_terms" />
                  </div>
                </body></html>
                """
            )
            return

        if path == "/events/kktix-login-required/registrations/new":
            MockTicketingHandler.refresh_hits += 1
            self._send_html(
                """
                <html><body>
                  <div id="registrationsNewApp">
                    <div class="alert">請先登入 KKTIX 帳號以購票</div>
                    <a class="btn btn-primary" href="/users/sign_in">登入</a>
                  </div>
                </body></html>
                """
            )
            return

        if path == "/cf-challenge":
            self._send_html(
                """
                <html><head><title>Just a moment...</title></head><body>
                  <div id="challenge-running">Checking if the site connection is secure</div>
                </body></html>
                """
            )
            return

        if path == "/waiting-page":
            self._send_html(
                "<html><head><title>請稍候</title></head><body><p>系統處理中，請稍候</p></body></html>"
            )
            return

        if path == "/cf-challenge-zh":
            self._send_html(
                """
                <html><head><title>請稍候</title></head><body>
                  <script src="/cdn-cgi/challenge-platform/h/b/orchestrate"></script>
                  <p>請稍候</p>
                </body></html>
                """
            )
            return

        # ---- KHAM (寬宏售票) mock pages ----
        if path == "/application/UTK02/UTK0201_000.aspx":
            self._send_html(
                """
                <html><body>
                  <script>var buyC = 1;</script>
                  <button id="BUY_TYPE_1" class="red">自行選位</button>
                  <button id="BUY_TYPE_2">電腦配位</button>
                  <table id="salesTable">
                    <tbody>
                      <tr><td>顏色</td><td>票區</td><td>票價</td><td>空位</td></tr>
                      <tr class="status_tr Soldout" id="AREA_SOLD" onclick="document.body.setAttribute('data-kham-area','AREA_SOLD')">
                        <td></td>
                        <td data-title="票區：">已售完區800元</td>
                        <td data-title="票價：">800</td>
                        <td data-title="空位：">已售完</td>
                      </tr>
                      <tr class="status_tr" id="AREA_A" onclick="document.body.setAttribute('data-kham-area','AREA_A')">
                        <td></td>
                        <td data-title="票區：">VIP區4880元</td>
                        <td data-title="票價：">4,880</td>
                        <td data-title="空位：">75</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0201_001.aspx":
            self._send_html(
                """
                <html><body>
                  <input type="number" id="AMOUNT" value="0" />
                  <input type="text" id="LOGIN_ID" value="" />
                  <input type="password" id="LOGIN_PWD" value="" />
                  <input type="text" id="CHK" value="" />
                  <a href="javascript:;" id="addcart"><button class="red" onclick="document.body.setAttribute('data-kham-cart','1')">加入購物車</button></a>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0201_.aspx":
            self._send_html(
                """
                <html><body>
                  <button id="GO_BUY2" class="red" onclick="document.body.setAttribute('data-kham-buy','2')">立即購票</button>
                  <button id="GO_BUY" class="red" onclick="document.body.setAttribute('data-kham-buy','1')">我要購票</button>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0201_00.aspx":
            self._send_html(
                """
                <html><body>
                  <table class="eventTABLE">
                    <tbody>
                      <tr><th>活動日期</th><th>地點</th><th>票價</th><th>訂購</th></tr>
                      <tr>
                        <td>2027/02/27(六)17:00</td><td>高雄巨蛋</td><td>2880</td>
                        <td><button class="red" onclick="document.body.setAttribute('data-kham-date','d1')">立即訂購</button></td>
                      </tr>
                      <tr>
                        <td>2027/02/28(日)17:00</td><td>高雄巨蛋</td><td>2880</td>
                        <td><button class="red" onclick="document.body.setAttribute('data-kham-date','d2')">立即訂購</button></td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0204_.aspx":
            self._send_html(
                """
                <html><body>
                  <table id="salesTable">
                    <tbody>
                      <tr><td>顏色</td><td>票區</td><td>票價</td><td>空位</td></tr>
                      <tr class="status_tr Soldout" id="AREA_SOLD" onclick="document.body.setAttribute('data-kham-area','AREA_SOLD')">
                        <td></td>
                        <td data-title="票區：">已售完區800元</td>
                        <td data-title="票價：">800</td>
                        <td data-title="空位：">已售完</td>
                      </tr>
                      <tr class="status_tr" id="AREA_A" onclick="document.body.setAttribute('data-kham-area','AREA_A')">
                        <td></td>
                        <td data-title="票區：">2樓紅區4680元</td>
                        <td data-title="票價：">4,680</td>
                        <td data-title="空位：">20</td>
                      </tr>
                      <tr class="status_tr" id="AREA_B" onclick="document.body.setAttribute('data-kham-area','AREA_B')">
                        <td></td>
                        <td data-title="票區：">平面特區3880元</td>
                        <td data-title="票價：">3,880</td>
                        <td data-title="空位：">熱賣中</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0205_.aspx":
            self._send_html(
                """
                <html><body>
                  <script>var currType = 'P1TYPE'; var currTypeName = '全票';</script>
                  <span id="SELECT_COUNT">0</span>
                  <div class="ticket">
                    <button class="green" onclick="document.body.setAttribute('data-kham-type','t1')">全票-NT$4680<div>0</div></button>
                    <button class="yellow" onclick="document.body.setAttribute('data-kham-type','t2')">身障票-NT$400<div>0</div></button>
                  </div>
                  <table id="TBL">
                    <tbody>
                      <tr>
                        <td class="empty up" title="平面座位區-10排-12號" onclick="khamSel(this,'r10-12')"></td>
                        <td class="people up"></td>
                        <td class="empty left" title="平面座位區-10排-14號" onclick="khamSel(this,'r10-14')"></td>
                      </tr>
                      <tr>
                        <td class="empty up" title="平面座位區-11排-10號" onclick="khamSel(this,'r11-10')"></td>
                        <td class="empty up" title="平面座位區-11排-11號" onclick="khamSel(this,'r11-11')"></td>
                        <td class="empty up" title="平面座位區-11排-12號" onclick="khamSel(this,'r11-12')"></td>
                      </tr>
                    </tbody>
                  </table>
                  <input type="text" id="LOGIN_ID" value="" />
                  <input type="password" id="LOGIN_PWD" value="" />
                  <input type="text" id="CHK" value="" />
                  <a href="javascript:;" id="addcart"><button class="red" onclick="document.body.setAttribute('data-kham-cart','1')">加入購物車</button></a>
                  <script>
                    function khamSel(el, id) {
                      el.className = 'empty selected up';
                      var c = document.getElementById('SELECT_COUNT');
                      c.textContent = String(parseInt(c.textContent || '0', 10) + 1);
                      var prev = document.body.getAttribute('data-kham-seats') || '';
                      document.body.setAttribute('data-kham-seats', prev + (prev ? ',' : '') + id);
                      document.body.setAttribute('data-kham-seat', id);
                    }
                  </script>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0204_variants.aspx":
            self._send_html(
                """
                <html><body>
                  <table id="salesTable">
                    <tbody>
                      <tr><td>顏色</td><td>票區</td><td>票價</td><td>空位</td></tr>
                      <tr class="status_tr soldout" id="AREA_LOWER" onclick="document.body.setAttribute('data-kham-area','AREA_LOWER')">
                        <td></td><td data-title="票區：">小寫售完區</td><td data-title="票價：">800</td><td data-title="空位：">10</td>
                      </tr>
                      <tr class="status_tr" id="AREA_ZERO" onclick="document.body.setAttribute('data-kham-area','AREA_ZERO')">
                        <td></td><td data-title="票區：">零位區</td><td data-title="票價：">1200</td><td data-title="空位：">0</td>
                      </tr>
                      <tr class="status_tr" id="AREA_TEMP_NONE" onclick="document.body.setAttribute('data-kham-area','AREA_TEMP_NONE')">
                        <td></td><td data-title="票區：">暫無空位區</td><td data-title="票價：">1500</td><td data-title="空位：">暫無空位</td>
                      </tr>
                      <tr class="status_tr" id="AREA_ONE" onclick="document.body.setAttribute('data-kham-area','AREA_ONE')">
                        <td></td><td data-title="票區：">僅剩一張區</td><td data-title="票價：">2800</td><td data-title="空位：">1</td>
                      </tr>
                      <tr class="status_tr" id="AREA_OK" onclick="document.body.setAttribute('data-kham-area','AREA_OK')">
                        <td></td><td data-title="票區：">尚有座位區</td><td data-title="票價：">3800</td><td data-title="空位：">5</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0204_all_soldout.aspx":
            self._send_html(
                """
                <html><body>
                  <table id="salesTable">
                    <tbody>
                      <tr class="status_tr Soldout" id="AREA_S1">
                        <td></td><td data-title="票區：">A區</td><td data-title="票價：">800</td><td data-title="空位：">已售完</td>
                      </tr>
                      <tr class="status_tr" id="AREA_S2">
                        <td></td><td data-title="票區：">B區</td><td data-title="票價：">1800</td><td data-title="空位：">0</td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0205_soldout.aspx":
            self._send_html(
                """
                <html><body>
                  <script>var currType = 'P1TYPE'; var currTypeName = '全票';</script>
                  <span id="SELECT_COUNT">0</span>
                  <table id="TBL">
                    <tbody>
                      <tr>
                        <td class="people up"></td>
                        <td class="people up"></td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0205_soldout_btn.aspx":
            self._send_html(
                """
                <html><body>
                  <script>var currType = 'P1TYPE';</script>
                  <span id="SELECT_COUNT">0</span>
                  <a id="backBtn" href="/application/UTK02/UTK0204_.aspx">重新選擇票區</a>
                  <table id="TBL">
                    <tbody>
                      <tr><td class="people up"></td></tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0205_legend.aspx":
            self._send_html(
                """
                <html><body>
                  <script>var currType = 'P1TYPE';</script>
                  <div>圖例：白色 可選位 / 灰色 已售完</div>
                  <span id="SELECT_COUNT">0</span>
                  <table id="TBL">
                    <tbody>
                      <tr>
                        <td class="empty up" title="平面座位區-1排-1號"></td>
                        <td class="people up"></td>
                      </tr>
                    </tbody>
                  </table>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0201_001_soldout.aspx":
            self._send_html(
                """
                <html><body>
                  <div class="msg">本票區已售完，請重新選擇票區</div>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0201_001_zero_select.aspx":
            self._send_html(
                """
                <html><body>
                  <select id="AMOUNT"><option value="0">0</option></select>
                </body></html>
                """
            )
            return

        if path == "/application/UTK02/UTK0205_dialog_soldout.aspx":
            self._send_html(
                """
                <html><body>
                  <div class="ui-dialog">
                    <div id="dialog-message">此票區已售完，請選擇其他票區</div>
                    <div class="ui-dialog-buttonpane">
                      <button onclick="document.getElementById('dialog-message').style.display='none'; document.body.setAttribute('data-dialog-closed','1')">確定</button>
                    </div>
                  </div>
                </body></html>
                """
            )
            return

        self.send_response(404)
        self.end_headers()


class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True


class UnitTests(unittest.TestCase):
    def test_captcha_assist_stops_quickly_when_ocr_fails(self):
        import captcha_assist

        driver = MagicMock()
        captures = {"n": 0}

        def fake_capture(drv, selectors=None):
            captures["n"] += 1
            return b"image-bytes"

        started = datetime.datetime.now()
        with patch.object(captcha_assist, "capture_captcha_image", side_effect=fake_capture), \
             patch.object(captcha_assist, "recognize_captcha", return_value=None):
            assist = captcha_assist.CaptchaAssist(
                timeout_s=1, max_retries=3, auto_ocr=True, prompt_enabled=False
            )
            self.assertFalse(assist.run(driver))
        elapsed = (datetime.datetime.now() - started).total_seconds()

        # The image cannot change without a reload, so only one immediate retry
        # is allowed and no retry delay is paid.
        self.assertEqual(captures["n"], 2)
        self.assertLess(elapsed, 0.2)

    def test_captcha_assist_fills_recognized_code(self):
        import captcha_assist

        driver = MagicMock()
        with patch.object(captcha_assist, "capture_captcha_image", return_value=b"img"), \
             patch.object(captcha_assist, "recognize_captcha", return_value="ab3d"), \
             patch.object(captcha_assist, "fill_captcha", return_value=True) as fill:
            assist = captcha_assist.CaptchaAssist(
                timeout_s=1, max_retries=3, auto_ocr=True, prompt_enabled=False
            )
            self.assertTrue(assist.run(driver))
        fill.assert_called_once()

    def test_warm_up_ocr_never_raises(self):
        import captcha_assist

        self.assertIn(captcha_assist.warm_up_ocr(), (True, False))

    def test_tixcraft_handover_url_detection(self):
        self.assertTrue(bot._tixcraft_is_handover_url("https://tixcraft.com/ticket/order/27_demo/1"))
        self.assertTrue(bot._tixcraft_is_handover_url("https://tixcraft.com/ticket/payment/27_demo/1"))
        self.assertFalse(bot._tixcraft_is_handover_url("https://tixcraft.com/ticket/ticket/27_demo/1"))
        self.assertFalse(bot._tixcraft_is_handover_url("https://tixcraft.com/ticket/area/27_demo/1"))
        self.assertFalse(bot._tixcraft_is_handover_url("https://tixcraft.com/activity/game/27_demo"))

    def test_load_config_from_repo(self):
        cfg = bot.load_config()
        self.assertIsNotNone(cfg)
        self.assertTrue(str(bot.homepage).startswith("http"))
        self.assertEqual(bot.browser, "chrome")
        self.assertEqual(bot.ticket_number, "2")

    def test_load_config_missing_file(self):
        cfg = bot.load_config("/nonexistent/settings.json")
        self.assertIsNone(cfg)

    def test_load_config_reads_debug_address(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "settings.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "homepage": "https://kktix.com",
                        "browser": "chrome",
                        "browser_debug_address": "127.0.0.1:9222",
                        "ticket_number": 2,
                    },
                    f,
                )
            bot.load_config(cfg_path)
            self.assertEqual(bot.browser_debug_address, "127.0.0.1:9222")

    def test_load_config_reads_tixcraft_computer_seat(self):
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                cfg_path = os.path.join(tmpdir, "settings.json")
                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump({"homepage": "https://tixcraft.com", "tixcraft": {}}, f)
                bot.load_config(cfg_path)
                self.assertTrue(bot.tixcraft_auto_press_computer_seat)

                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump(
                        {"homepage": "https://tixcraft.com", "tixcraft": {"auto_press_computer_seat": False}},
                        f,
                    )
                bot.load_config(cfg_path)
                self.assertFalse(bot.tixcraft_auto_press_computer_seat)
        finally:
            bot.load_config()

    def test_settings_load_json_defaults(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = os.path.join(tmpdir, "settings.json")
            cfg = settings.load_json(missing)
            self.assertEqual(cfg["homepage"], "https://tixcraft.com")
            self.assertEqual(cfg["browser"], "chrome")
            self.assertEqual(cfg["ticket_number"], 2)
            self.assertIn("kham", cfg)
            self.assertTrue(cfg["kham"]["date_auto_select"]["enable"])
            self.assertTrue(cfg["kham"]["area_auto_select"]["enable"])
            self.assertTrue(cfg["kham"]["auto_select_seat"])
            self.assertTrue(cfg["kham"]["auto_press_add_cart"])
            self.assertTrue(cfg["kham"]["auto_press_computer_seat"])

    def test_settings_parse_sale_time_text(self):
        self.assertEqual(settings.parse_sale_time_text(""), "")
        self.assertEqual(settings.parse_sale_time_text("   "), "")
        self.assertEqual(settings.parse_sale_time_text(None), "")
        self.assertEqual(
            settings.parse_sale_time_text("2026/12/26 12:00"),
            "2026/12/26 12:00:00",
        )
        self.assertEqual(
            settings.parse_sale_time_text(" 2026/12/26 12:00:30 "),
            "2026/12/26 12:00:30",
        )
        self.assertIsNone(settings.parse_sale_time_text("not a time"))
        self.assertIsNone(settings.parse_sale_time_text("2026/13/45 99:99"))

    def test_settings_split_sale_time_text(self):
        self.assertEqual(settings.split_sale_time_text(""), ("", "", "", "", ""))
        self.assertEqual(
            settings.split_sale_time_text("2026/12/26 12:00:00"),
            ("2026", "12", "26", "12", "00"),
        )
        self.assertEqual(
            settings.split_sale_time_text("2026/12/26 12:30"),
            ("2026", "12", "26", "12", "30"),
        )
        self.assertIsNone(settings.split_sale_time_text("bogus"))

    def test_settings_compose_sale_time_text(self):
        self.assertEqual(settings.compose_sale_time_text("", "", "", "", ""), "")
        self.assertEqual(settings.compose_sale_time_text(None, None, None, None, None), "")
        self.assertEqual(
            settings.compose_sale_time_text("2026", "12", "26", "12", "0"),
            "2026/12/26 12:00:00",
        )
        self.assertEqual(
            settings.compose_sale_time_text(" 2026 ", " 12 ", " 26 ", " 12 ", " 30 "),
            "2026/12/26 12:30:00",
        )
        # Incomplete or invalid input is rejected.
        self.assertIsNone(settings.compose_sale_time_text("2026", "", "26", "12", "0"))
        self.assertIsNone(settings.compose_sale_time_text("2026", "13", "26", "12", "0"))
        self.assertIsNone(settings.compose_sale_time_text("2026", "12", "32", "12", "0"))
        self.assertIsNone(settings.compose_sale_time_text("2026", "12", "26", "24", "0"))
        self.assertIsNone(settings.compose_sale_time_text("2026", "12", "26", "12", "60"))
        self.assertIsNone(settings.compose_sale_time_text("26", "12", "26", "12", "0"))
        self.assertIsNone(settings.compose_sale_time_text("2026", "aa", "26", "12", "0"))

    def test_tixcraft_area_keyword_matches_ignores_formatting(self):
        self.assertTrue(bot._tixcraft_area_keyword_matches("3880", "A1 Zone $3,880"))
        self.assertTrue(bot._tixcraft_area_keyword_matches("$3,880", "A1 Zone 3880"))
        self.assertTrue(bot._tixcraft_area_keyword_matches("搖滾區", "1F 搖滾區 剩餘 5 張"))
        self.assertTrue(bot._tixcraft_area_keyword_matches("", "anything"))
        self.assertTrue(bot._tixcraft_area_keyword_matches("$", "anything"))
        self.assertFalse(bot._tixcraft_area_keyword_matches("3880", "A1 Zone $3,780"))
        self.assertFalse(bot._tixcraft_area_keyword_matches("3880", ""))

    @staticmethod
    def _area_row(text, label="", cls="", href="", el_id="", visible=True):
        return {
            "el": None,
            "text": text,
            "label": label,
            "cls": cls,
            "id": el_id,
            "href": href,
            "visible": visible,
        }

    def _multi_zone_rows(self):
        return [
            self._area_row("A區 剩餘 2", "3880 區", href="/t/a"),
            self._area_row("B區 熱賣中", "3880 區", href="/t/b"),
            self._area_row("C區 剩餘 18", "3880 區", href="/t/c"),
            self._area_row("D區 剩餘 1", "3880 區", href="/t/d"),
            self._area_row("E區 熱賣中", "2880 區", href="/t/e"),
        ]

    @staticmethod
    def _area_names(candidates):
        return [row["text"].split()[0] for row in candidates]

    def test_snapshot_area_links_returns_rows(self):
        rows = [self._area_row("2F站區GA 剩餘 63", "$3880"), "not a row"]
        driver = MagicMock()
        driver.execute_script.return_value = rows

        with patch.object(bot, "driver", driver):
            self.assertEqual(bot._tixcraft_snapshot_area_links(MagicMock()), rows[:1])

    def test_snapshot_area_links_reports_a_failed_read(self):
        driver = MagicMock()
        driver.execute_script.side_effect = RuntimeError("stale element")
        with patch.object(bot, "driver", driver):
            self.assertIsNone(bot._tixcraft_snapshot_area_links(MagicMock()))

        driver = MagicMock()
        driver.execute_script.return_value = None
        with patch.object(bot, "driver", driver):
            self.assertIsNone(bot._tixcraft_snapshot_area_links(MagicMock()))

    def test_area_unavailable_reason(self):
        reason = bot._tixcraft_area_unavailable_reason
        self.assertIsNone(reason(self._area_row("A區 熱賣中"), 2))
        self.assertIsNone(reason(self._area_row("A區 剩餘 2"), 2))
        self.assertEqual(reason(self._area_row("A區 剩餘 1"), 2), "only 1 left, need 2")
        self.assertEqual(reason(self._area_row("A區 已售完"), 2), "sold out")
        self.assertEqual(reason(self._area_row("A區", cls="btn SoldOut"), 2), "sold-out class")
        self.assertEqual(reason(self._area_row("A區", visible=False), 2), "link is not visible")

    def test_area_key_prefers_id_then_href_then_text(self):
        key = bot._tixcraft_area_key
        self.assertEqual(key(self._area_row("A區", el_id="a1", href="/t/a")), "id:a1")
        self.assertEqual(key(self._area_row("A區", href="/t/a")), "href:/t/a")
        self.assertEqual(key(self._area_row("A 區", "$3,880")), "text:A區|3880")

    def test_area_match_text_keeps_link_and_label_apart(self):
        # "剩餘 3" next to the label "880" must not read as the price 3880.
        row = self._area_row("X區 剩餘 3", "880")
        match_text = bot._tixcraft_area_match_text(row)
        self.assertFalse(bot._tixcraft_area_keyword_matches("3880", match_text))
        self.assertTrue(bot._tixcraft_area_keyword_matches("880", match_text))
        self.assertTrue(bot._tixcraft_area_keyword_matches("X區", match_text))

    def test_rank_area_candidates_prefers_most_seats(self):
        candidates, keyword, diag = bot._tixcraft_rank_area_candidates(
            self._multi_zone_rows(), ["3880", "2880"], bot.CONST_FROM_TOP_TO_BOTTOM, 2
        )
        # No remaining count first, then the highest count. D has too few
        # seats, and E belongs to a keyword that is only a fallback.
        self.assertEqual(self._area_names(candidates), ["B區", "C區", "A區"])
        self.assertEqual(keyword, "3880")
        self.assertIn(("D區 剩餘 1 | 3880 區", "only 1 left, need 2"), diag)

    def test_rank_area_candidates_mode_breaks_ties(self):
        rows = [
            self._area_row("A區 熱賣中", "3880", href="/t/a"),
            self._area_row("B區 剩餘 9", "3880", href="/t/b"),
            self._area_row("C區 熱賣中", "3880", href="/t/c"),
        ]
        rank = bot._tixcraft_rank_area_candidates

        candidates, _, _ = rank(rows, ["3880"], bot.CONST_FROM_TOP_TO_BOTTOM, 2)
        self.assertEqual(self._area_names(candidates), ["A區", "C區", "B區"])

        candidates, _, _ = rank(rows, ["3880"], bot.CONST_FROM_BOTTOM_TO_TOP, 2)
        self.assertEqual(self._area_names(candidates), ["C區", "A區", "B區"])

        with patch("random.shuffle", side_effect=lambda seq: seq.reverse()):
            candidates, _, _ = rank(rows, ["3880"], bot.CONST_RANDOM, 2)
        self.assertEqual(self._area_names(candidates), ["C區", "A區", "B區"])

    def test_rank_area_candidates_falls_back_to_later_keyword(self):
        candidates, keyword, _ = bot._tixcraft_rank_area_candidates(
            self._multi_zone_rows(), ["9999", "2880"], bot.CONST_FROM_TOP_TO_BOTTOM, 2
        )
        self.assertEqual(self._area_names(candidates), ["E區"])
        self.assertEqual(keyword, "2880")

        candidates, keyword, diag = bot._tixcraft_rank_area_candidates(
            self._multi_zone_rows(), ["9999"], bot.CONST_FROM_TOP_TO_BOTTOM, 2
        )
        self.assertEqual(candidates, [])
        self.assertEqual(keyword, "")
        self.assertIn(("B區 熱賣中 | 3880 區", "keyword not found"), diag)

    def test_rank_area_candidates_leaves_out_skipped_areas(self):
        rank = bot._tixcraft_rank_area_candidates
        rows = self._multi_zone_rows()

        candidates, keyword, diag = rank(
            rows, ["3880", "2880"], bot.CONST_FROM_TOP_TO_BOTTOM, 2, {"href:/t/b": 12.4}
        )
        self.assertEqual(self._area_names(candidates), ["C區", "A區"])
        self.assertEqual(keyword, "3880")
        self.assertIn(("B區 熱賣中 | 3880 區", "skipped after sold out (12s left)"), diag)

        # With the whole first tier set aside the next keyword takes over.
        skipped = {"href:/t/a": 5.0, "href:/t/b": 5.0, "href:/t/c": 5.0}
        candidates, keyword, _ = rank(
            rows, ["3880", "2880"], bot.CONST_FROM_TOP_TO_BOTTOM, 2, skipped
        )
        self.assertEqual(self._area_names(candidates), ["E區"])
        self.assertEqual(keyword, "2880")

    def test_rank_area_candidates_without_keyword_keeps_page_order(self):
        rank = bot._tixcraft_rank_area_candidates
        rows = self._multi_zone_rows()

        candidates, keyword, _ = rank(rows, [], bot.CONST_FROM_TOP_TO_BOTTOM, 2)
        self.assertEqual(self._area_names(candidates), ["A區", "B區", "C區", "E區"])
        self.assertEqual(keyword, "")

        candidates, _, _ = rank(rows, [], bot.CONST_FROM_BOTTOM_TO_TOP, 2)
        self.assertEqual(self._area_names(candidates), ["E區", "C區", "B區", "A區"])

    def test_area_sold_out_cooldown(self):
        state = bot._tixcraft_area_skip
        saved = dict(state)
        url = "https://tixcraft.com/ticket/area/x"
        try:
            state.update({"url": None, "until": {}, "last_pick": None})
            self.assertEqual(bot._tixcraft_active_area_skips(url), {})

            # Nothing was picked by the bot, so there is nothing to set aside.
            bot._tixcraft_mark_last_area_sold_out()
            self.assertEqual(state["until"], {})

            state["last_pick"] = ("href:/t/b", "B區 熱賣中")
            with patch.object(bot.time, "time", return_value=1000.0):
                bot._tixcraft_mark_last_area_sold_out()
            self.assertIsNone(state["last_pick"])

            with patch.object(bot.time, "time", return_value=1010.0):
                self.assertEqual(
                    bot._tixcraft_active_area_skips(url),
                    {"href:/t/b": bot.TIXCRAFT_AREA_SKIP_COOLDOWN_S - 10.0},
                )

            expired = 1000.0 + bot.TIXCRAFT_AREA_SKIP_COOLDOWN_S + 1.0
            with patch.object(bot.time, "time", return_value=expired):
                self.assertEqual(bot._tixcraft_active_area_skips(url), {})

            # Another area page starts with a clean slate.
            state["until"] = {"href:/t/b": float("inf")}
            self.assertEqual(bot._tixcraft_active_area_skips(url + "2"), {})
        finally:
            state.clear()
            state.update(saved)

    def test_area_keyword_miss_diagnostic_lists_reasons(self):
        import io
        from contextlib import redirect_stdout

        bot._tixcraft_area_diag["url"] = None
        bot._tixcraft_area_diag["keyword"] = None

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            bot._tixcraft_report_area_keyword_miss(
                "https://tixcraft.com/ticket/area/x",
                "3880",
                [
                    ("2F站區GA $3880 剩餘 1", "only 1 left, need 2"),
                    ("1F搖滾區 $7980", "keyword not found"),
                ],
            )

        output = buffer.getvalue()
        self.assertIn("only 1 left, need 2", output)
        self.assertIn("keyword not found", output)

    def test_load_config_reads_kham_section(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "settings.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "homepage": "https://kham.com.tw/",
                        "browser": "chrome",
                        "ticket_number": 2,
                        "kham": {
                            "date_auto_select": {"enable": True, "mode": "from bottom to top", "date_keyword": "02/28"},
                            "area_auto_select": {"enable": True, "mode": "random", "area_keyword": "特區"},
                            "auto_select_seat": False,
                            "auto_press_add_cart": False,
                            "auto_press_computer_seat": False,
                        },
                    },
                    f,
                )
            bot.load_config(cfg_path)
            self.assertEqual(bot.kham_date_keyword, "02/28")
            self.assertEqual(bot.kham_date_auto_select_mode, "from bottom to top")
            self.assertEqual(bot.kham_area_keyword, "特區")
            self.assertEqual(bot.kham_area_auto_select_mode, "random")
            self.assertFalse(bot.kham_auto_select_seat)
            self.assertFalse(bot.kham_auto_press_add_cart)
            self.assertFalse(bot.kham_auto_press_computer_seat)

    def test_kham_extract_seat_row(self):
        self.assertEqual(bot._kham_extract_seat_row("平面座位區-10排-12號"), "10")
        self.assertEqual(bot._kham_extract_seat_row("第11排第5號"), "11")
        self.assertIsNone(bot._kham_extract_seat_row(""))
        self.assertIsNone(bot._kham_extract_seat_row("沒有排號"))

    def test_kham_extract_seat_number_and_consecutive_run(self):
        self.assertEqual(bot._kham_extract_seat_number("平面座位區-10排-12號"), 12)
        self.assertIsNone(bot._kham_extract_seat_number("平面座位區-10排"))
        self.assertIsNone(bot._kham_extract_seat_number(""))

        # 10, 11, 12 are consecutive; 14 is separate.
        self.assertEqual(
            bot._kham_longest_consecutive_run([(12, "a"), (10, "b"), (11, "c"), (14, "d")]),
            ["b", "c", "a"],
        )
        # No consecutive pair: the first (lowest) seat wins.
        self.assertEqual(
            bot._kham_longest_consecutive_run([(12, "a"), (10, "b"), (14, "d")]),
            ["b"],
        )
        # None seat numbers are ignored.
        self.assertEqual(
            bot._kham_longest_consecutive_run([(1, "x"), (2, "y"), (None, "z")]),
            ["x", "y"],
        )

    def test_is_page_dialog_open(self):
        # No dialog present.
        driver = MagicMock()
        driver.find_element.side_effect = Exception("not found")
        with patch.object(bot, "driver", driver):
            self.assertFalse(bot._is_page_dialog_open())

        # jQuery UI dialog visible with text.
        driver = MagicMock()
        el = MagicMock()
        el.is_displayed.return_value = True
        el.text = "請於10分鐘內完成結帳"
        driver.find_element.return_value = el
        with patch.object(bot, "driver", driver):
            self.assertTrue(bot._is_page_dialog_open())

        # Dialog element exists but is hidden / empty.
        driver = MagicMock()
        el = MagicMock()
        el.is_displayed.return_value = False
        el.text = ""
        driver.find_element.return_value = el
        with patch.object(bot, "driver", driver):
            self.assertFalse(bot._is_page_dialog_open())

    def test_helper_functions(self):
        self.assertEqual(bot.find_between("abc【XYZ】def", "【", "】"), "XYZ")
        self.assertEqual(bot.find_between("no markers", "【", "】"), "")
        self.assertEqual(bot.convert_string_to_pattern("AB12", dynamic_length=False), r"[A-Z][A-Z][\d][\d]")
        self.assertEqual(bot.convert_string_to_pattern("AB12", dynamic_length=True), r"[A-Z]+[\d]+")

    def test_get_answer_list_no_unbound_local_error(self):
        # Short trailing options previously triggered UnboundLocalError on maybe_delimitor.
        question = "測試題目？（範例：1A）1A"
        ans_list, delim = bot.get_answer_list_by_question(question)
        self.assertIsInstance(ans_list, list)
        self.assertEqual(delim, "")

    def test_select_target_index(self):
        self.assertEqual(bot._select_target_index(0, bot.CONST_FROM_TOP_TO_BOTTOM), -1)
        self.assertEqual(bot._select_target_index(3, bot.CONST_FROM_TOP_TO_BOTTOM), 0)
        self.assertEqual(bot._select_target_index(3, bot.CONST_FROM_BOTTOM_TO_TOP), 2)
        idx = bot._select_target_index(3, bot.CONST_RANDOM)
        self.assertIn(idx, (0, 1, 2))

    def test_tixcraft_parse_sale_datetime(self):
        self.assertEqual(
            bot._tixcraft_parse_sale_datetime("售票時間：2026/12/01 (二) 12:00"),
            bot.datetime(2026, 12, 1, 12, 0, 0),
        )
        self.assertEqual(
            bot._tixcraft_parse_sale_datetime("2026-12-31 23:59:59"),
            bot.datetime(2026, 12, 31, 23, 59, 59),
        )
        self.assertEqual(
            bot._tixcraft_parse_sale_datetime("2026/01/02"),
            bot.datetime(2026, 1, 2, 0, 0, 0),
        )
        self.assertIsNone(bot._tixcraft_parse_sale_datetime(""))
        self.assertIsNone(bot._tixcraft_parse_sale_datetime("no date or time here"))

    def test_tixcraft_sale_refresh_interval(self):
        tiers = bot.TIXCRAFT_SALE_REFRESH_DEFAULT_TIERS
        # Further away than every tier: no refresh at all.
        self.assertEqual(bot._tixcraft_sale_refresh_interval(7200, tiers), 0.0)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(3601, tiers), 0.0)
        # The tightest tier that still covers the remaining time wins.
        self.assertEqual(bot._tixcraft_sale_refresh_interval(3600, tiers), 30)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(3000, tiers), 30)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(601, tiers), 30)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(600, tiers), 5)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(61, tiers), 5)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(60, tiers), 1)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(11, tiers), 1)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(10, tiers), 0.3)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(0.5, tiers), 0.3)
        # Unusable input is ignored instead of raising.
        self.assertEqual(bot._tixcraft_sale_refresh_interval(30, [{"before_s": "x"}]), 0.0)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(30, None), 0.0)
        self.assertEqual(bot._tixcraft_sale_refresh_interval(None, tiers), 0.0)

    def test_tixcraft_sale_refresh_due(self):
        schedule = {"key": None, "next_refresh_at": 0.0}
        key = ("2026/12/26 12:00:00", 30)
        # A new key makes the next refresh due immediately.
        self.assertTrue(bot._tixcraft_sale_refresh_due(schedule, key, 100.0, 30))
        self.assertEqual(schedule["next_refresh_at"], 130.0)
        # Too early: not due, and the schedule is left alone.
        self.assertFalse(bot._tixcraft_sale_refresh_due(schedule, key, 110.0, 30))
        self.assertEqual(schedule["next_refresh_at"], 130.0)
        self.assertTrue(bot._tixcraft_sale_refresh_due(schedule, key, 130.0, 30))
        self.assertEqual(schedule["next_refresh_at"], 160.0)
        # Switching to a faster tier refreshes immediately.
        faster = ("2026/12/26 12:00:00", 5)
        self.assertTrue(bot._tixcraft_sale_refresh_due(schedule, faster, 131.0, 5))
        self.assertEqual(schedule["next_refresh_at"], 136.0)

    def test_driver_closed_error_detection(self):
        self.assertTrue(bot._is_driver_closed_error(Exception("invalid session id")))
        self.assertTrue(bot._is_driver_closed_error(Exception("chrome not reachable")))
        self.assertFalse(bot._is_driver_closed_error(Exception("some unrelated error")))

    def _make_alert_driver(self, text):
        alert = MagicMock()
        alert.text = text
        driver_mock = MagicMock()
        driver_mock.switch_to.alert = alert
        return driver_mock, alert

    def test_handle_native_alert_accepts_known_alert(self):
        driver_mock, alert = self._make_alert_driver("尚未啟售")
        with patch.object(bot, "driver", driver_mock), patch.object(bot.time, "sleep"):
            handled, should_quit = bot._handle_native_alert(
                "https://tixcraft.com/activity/game/26_demo"
            )
        self.assertTrue(handled)
        self.assertFalse(should_quit)
        alert.accept.assert_called_once()

    def test_handle_native_alert_accepts_tixcraft_sold_out_alert(self):
        driver_mock, alert = self._make_alert_driver("此區域票券已售完")
        with patch.object(bot, "driver", driver_mock), \
             patch.object(bot, "_tixcraft_go_back_to_area") as go_back:
            handled, should_quit = bot._handle_native_alert(
                "https://tixcraft.com/ticket/ticket/26_demo/a1"
            )
        self.assertTrue(handled)
        self.assertFalse(should_quit)
        alert.accept.assert_called_once()
        go_back.assert_called_once()

    def test_handle_native_alert_leaves_unknown_alert_open(self):
        driver_mock, alert = self._make_alert_driver("驗證碼錯誤")
        with patch.object(bot, "driver", driver_mock):
            handled, should_quit = bot._handle_native_alert(
                "https://tixcraft.com/ticket/ticket/26_demo/a1"
            )
        self.assertTrue(handled)
        self.assertFalse(should_quit)
        alert.accept.assert_not_called()
        alert.dismiss.assert_not_called()

    def test_handle_native_alert_without_alert(self):
        driver_mock = MagicMock()
        type(driver_mock.switch_to).alert = property(
            lambda self: (_ for _ in ()).throw(bot.NoAlertPresentException())
        )
        with patch.object(bot, "driver", driver_mock):
            self.assertEqual(
                bot._handle_native_alert("https://tixcraft.com/"), (False, False)
            )

    def test_unsupported_browser_raises(self):
        with self.assertRaises(ValueError):
            bot.create_driver("safari")

    def test_create_driver_attaches_to_debug_address(self):
        options = MagicMock()
        chrome_mock = MagicMock()
        with patch.object(bot.webdriver, "ChromeOptions", return_value=options), \
             patch.object(bot.webdriver, "Chrome", return_value=chrome_mock):
            driver = bot.create_driver("chrome", debug_address="127.0.0.1:9222")
            options.add_experimental_option.assert_any_call(
                "debuggerAddress", "127.0.0.1:9222"
            )
            # excludeSwitches is launch-only and must NOT be sent in attach mode.
            passed_options = [
                call.args[0] for call in options.add_experimental_option.call_args_list
            ]
            self.assertNotIn("excludeSwitches", passed_options)
            self.assertEqual(driver, chrome_mock)

    def test_firefox_attach_raises(self):
        with self.assertRaises(ValueError):
            bot.create_driver("firefox", debug_address="127.0.0.1:9222")

    def test_is_blank_page(self):
        self.assertTrue(bot._is_blank_page(None))
        self.assertTrue(bot._is_blank_page(""))
        self.assertTrue(bot._is_blank_page("about:blank"))
        self.assertTrue(bot._is_blank_page("data:,"))
        self.assertFalse(bot._is_blank_page("https://kktix.com"))

    def _make_mock_checkbox(self, text, displayed=True, selected=False):
        checkbox = MagicMock()
        checkbox.text = text
        checkbox.is_displayed.return_value = displayed
        checkbox.is_selected.return_value = selected

        label = MagicMock()
        label.text = text
        parent = MagicMock()
        parent.text = text

        def find_element(by, value):
            if value == 'ancestor::label[1]':
                return label
            return parent

        checkbox.find_element.side_effect = find_element
        return checkbox

    def test_kktix_is_agreement_checkbox(self):
        self.assertTrue(bot._kktix_is_agreement_checkbox(
            self._make_mock_checkbox("我同意KKTIX系統所分配之門票，購買後將不能更改或退款。")
        ))
        self.assertTrue(bot._kktix_is_agreement_checkbox(
            self._make_mock_checkbox("我已經閱讀並同意 服務條款 與 隱私權政策。")
        ))
        self.assertFalse(bot._kktix_is_agreement_checkbox(
            self._make_mock_checkbox("訂閱電子報")
        ))
        self.assertFalse(bot._kktix_is_agreement_checkbox(
            self._make_mock_checkbox("我同意", displayed=False)
        ))

    def test_kktix_agree_terms_checks_all_agreement_checkboxes(self):
        agree = self._make_mock_checkbox("我同意KKTIX系統所分配之門票，購買後將不能更改或退款。")
        privacy = self._make_mock_checkbox("我已經閱讀並同意 服務條款 與 隱私權政策。")

        driver_mock = MagicMock()
        driver_mock.find_element.return_value = agree
        driver_mock.find_elements.return_value = [agree, privacy]

        with patch.object(bot, "driver", driver_mock):
            bot.kktix_agree_terms()

        self.assertTrue(agree.click.called)
        self.assertTrue(privacy.click.called)

    def test_kktix_agree_terms_checks_agreement_radio(self):
        # The "我同意KKTIX系統所分配之門票..." control is rendered as a radio.
        radio = self._make_mock_checkbox("我同意KKTIX系統所分配之門票，購買後將不能更改或退款。")

        driver_mock = MagicMock()
        driver_mock.find_element.side_effect = Exception("no person_agree_terms")
        driver_mock.find_elements.return_value = [radio]

        with patch.object(bot, "driver", driver_mock):
            bot.kktix_agree_terms()

        self.assertTrue(radio.click.called)

    def test_kktix_registration_form_checks_agreement_and_confirms(self):
        agree = self._make_mock_checkbox("我同意KKTIX系統所分配之門票，購買後將不能更改或退款。")

        driver_mock = MagicMock()
        driver_mock.find_element.return_value = agree
        driver_mock.find_elements.return_value = [agree]

        with patch.object(bot, "driver", driver_mock), \
             patch.object(bot, "kktix_has_human_verification", return_value=(False, None)), \
             patch.object(bot, "auto_press_next_step_button", True), \
             patch.object(bot, "kktix_press_next_button") as mock_press:
            result = bot.kktix_registration_form(
                "https://kktix.com/events/x/registrations/123", -1
            )

        self.assertEqual(result, -1)
        self.assertTrue(agree.click.called)
        mock_press.assert_called_once()

    def test_kktix_registration_form_waits_for_captcha(self):
        agree = self._make_mock_checkbox("我同意KKTIX系統所分配之門票，購買後將不能更改或退款。")
        captcha_input = MagicMock()
        captcha_input.get_attribute.return_value = ""  # empty -> not filled yet

        driver_mock = MagicMock()
        driver_mock.find_element.return_value = agree
        driver_mock.find_elements.return_value = [agree]

        with patch.object(bot, "driver", driver_mock), \
             patch.object(bot, "kktix_has_human_verification", return_value=(True, captcha_input)), \
             patch.object(bot, "auto_press_next_step_button", True), \
             patch.object(bot, "kktix_press_next_button") as mock_press:
            result = bot.kktix_registration_form(
                "https://kktix.com/events/x/registrations/123", -1
            )

        self.assertEqual(result, -1)
        self.assertTrue(agree.click.called)
        mock_press.assert_not_called()

    def _make_mock_button(self, text, displayed=True, enabled=True, disabled=False, cls="btn btn-primary"):
        btn = MagicMock()
        btn.text = text
        btn.is_displayed.return_value = displayed
        btn.is_enabled.return_value = enabled

        def get_attribute(attr):
            if attr == "disabled":
                return "disabled" if disabled else None
            if attr == "class":
                return cls
            return None

        btn.get_attribute.side_effect = get_attribute
        return btn

    def test_find_next_button_prefers_computer_seat_assignment(self):
        manual = self._make_mock_button("自行選位")
        computer = self._make_mock_button("電腦配位")

        driver_mock = MagicMock()
        driver_mock.find_elements.return_value = [manual, computer]

        result = bot._find_clickable_kktix_next_button(driver_mock)
        self.assertEqual(result, computer)

    def test_find_next_button_falls_back_to_next_step(self):
        next_btn = self._make_mock_button("下一步")
        driver_mock = MagicMock()
        driver_mock.find_elements.return_value = [next_btn]

        result = bot._find_clickable_kktix_next_button(driver_mock)
        self.assertEqual(result, next_btn)

    def test_kktix_event_redirect_uses_driver_get(self):
        link = MagicMock()
        link.is_displayed.return_value = True
        link.is_enabled.return_value = True
        link.get_attribute.return_value = "https://kktix.com/events/x/registrations/new"

        driver_mock = MagicMock()
        driver_mock.find_elements.return_value = [link]

        with patch.object(bot, "driver", driver_mock):
            result = bot.kktix_event_redirect(
                "https://mugenlive.kktix.cc/events/kanho-yakushiji-10th-2026-hk"
            )

        self.assertTrue(result)
        driver_mock.get.assert_called_once_with(
            "https://kktix.com/events/x/registrations/new"
        )
        link.click.assert_not_called()

    def test_tixcraft_press_confirm_button_text_fallback(self):
        fake_button = MagicMock()
        fake_button.text = "確認張數"
        fake_button.is_enabled.return_value = True
        fake_driver = MagicMock()
        fake_driver.find_element.side_effect = Exception("not found")
        fake_driver.find_elements.return_value = [fake_button]

        with patch.object(bot, "driver", fake_driver):
            self.assertTrue(bot.tixcraft_press_confirm_button())

        fake_button.click.assert_called_once()

    def test_parse_keywords(self):
        self.assertEqual(bot._parse_keywords(""), [])
        self.assertEqual(bot._parse_keywords("VIP, $3800， $2800; A區"), ["VIP", "$3800", "$2800", "A區"])
        self.assertEqual(bot._parse_keywords("VIP, $3,800, $2,800"), ["VIP", "$3,800", "$2,800"])
        self.assertEqual(bot._parse_keywords("$3,800,$2,800"), ["$3,800", "$2,800"])

    def test_normalize_kktix_match_text(self):
        self.assertEqual(bot._normalize_kktix_match_text("VIP 搖滾區 TWD$3,800"), "vip 搖滾區 twd$3800")
        self.assertIn(
            bot._normalize_kktix_match_text("$3800"),
            bot._normalize_kktix_match_text("VIP 搖滾區 TWD$3,800"),
        )
        self.assertIn(
            bot._normalize_kktix_match_text("$3,800"),
            bot._normalize_kktix_match_text("VIP 搖滾區 TWD$3800"),
        )

    def test_pause_resume_state_shared_between_settings_and_bot(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pause_file = os.path.join(tmpdir, ".bot_paused")
            self.assertFalse(settings.is_bot_paused(pause_file))
            self.assertFalse(bot.is_bot_paused(pause_file))

            # Toggle via settings -> visible to chrome_tixcraft
            self.assertTrue(settings.toggle_bot_paused(pause_file))
            self.assertTrue(bot.is_bot_paused(pause_file))

            # Toggle again -> resumed
            self.assertFalse(settings.toggle_bot_paused(pause_file))
            self.assertFalse(bot.is_bot_paused(pause_file))

            # Explicit set/clear
            bot.set_bot_paused(True, pause_file)
            self.assertTrue(settings.is_bot_paused(pause_file))
            settings.set_bot_paused(False, pause_file)
            self.assertFalse(bot.is_bot_paused(pause_file))

    def test_parse_debug_address_and_launch_debug_chrome(self):
        self.assertEqual(settings.parse_debug_address(""), ("127.0.0.1", 9222))
        self.assertEqual(settings.parse_debug_address("127.0.0.1:9333"), ("127.0.0.1", 9333))
        self.assertEqual(settings.parse_debug_address("invalid"), ("127.0.0.1", 9222))

        with patch.object(settings, "find_chrome_executable", return_value="/fake/chrome"), \
             patch.object(settings.subprocess, "Popen") as popen_mock:
            settings.launch_debug_chrome("https://kktix.com", "127.0.0.1:9222", profile_dir="/tmp/prof")
            popen_mock.assert_called_once_with([
                "/fake/chrome",
                "--remote-debugging-port=9222",
                "--user-data-dir=/tmp/prof",
                "https://kktix.com",
            ])

    def test_open_browser_pauses_bot_fills_debug_addr_and_resets_on_homepage_change(self):
        for url in ("https://kktix.com", "https://tixcraft.com"):
            combo_hp = MagicMock()
            combo_br = MagicMock()
            txt_addr = MagicMock()
            txt_addr_val = MagicMock()
            combo_hp.get.return_value = url
            txt_addr.get.return_value = ""
            with patch.object(settings, "set_bot_paused") as pause_mock, \
                 patch.object(settings, "update_pause_ui") as ui_mock, \
                 patch.object(settings, "btn_save_act", return_value=True) as save_mock, \
                 patch.object(settings, "launch_debug_chrome") as launch_mock, \
                 patch.dict(settings.__dict__, {
                     "combo_homepage": combo_hp,
                     "combo_browser": combo_br,
                     "txt_browser_debug_address": txt_addr,
                     "txt_browser_debug_address_value": txt_addr_val,
                 }):
                settings.btn_open_browser_clicked()
                pause_mock.assert_called_once_with(True)
                ui_mock.assert_called_once_with(True)
                combo_br.set.assert_called_once_with("chrome")
                txt_addr_val.set.assert_called_once_with("127.0.0.1:9222")
                save_mock.assert_called_once_with(slience_mode=True)
                launch_mock.assert_called_once_with(url, debug_address="127.0.0.1:9222")
                txt_addr_val.reset_mock()

                with patch.object(settings, "showHideBlocks") as show_hide_mock:
                    settings.callbackHomepageOnChange(None)
                    txt_addr_val.set.assert_called_once_with("")
                    show_hide_mock.assert_called_once_with()


class SeleniumIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingTCPServer(("127.0.0.1", 0), MockTicketingHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        bot.load_config()
        # These pages are not tied to the operator's real event, so a sale_time
        # left in settings.json must not suppress the refreshes they expect.
        bot.tixcraft_sale_time = ""
        # The CAPTCHA flags in settings.json are the operator's choice; these
        # mocked pages must not inherit them.
        bot.captcha_assist_enabled = False
        bot.captcha_auto_ocr_enabled = False
        cls.driver = bot.create_driver(browser_name="chrome", headless=True, debug_address="")
        bot.driver = cls.driver

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "driver", None) is not None:
            cls.driver.quit()
            bot.driver = None
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        # An area picked or set aside by an earlier test must not leak into
        # this one.
        bot._tixcraft_area_skip.update({"url": None, "until": {}, "last_pick": None})
        bot._tixcraft_area_pick_log["signature"] = None

    def test_tixcraft_redirect(self):
        url = f"{self.base_url}/activity/detail/26_demo"
        self.driver.get(url)
        redirected = bot.tixcraft_redirect(self.driver.current_url)
        self.assertTrue(redirected)
        self.assertTrue(self.driver.current_url.endswith("/activity/game/26_demo"))

    def test_tixcraft_date_auto_select_modes_and_keyword(self):
        # Top-to-bottom without keyword
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/activity/game/26_demo")
        self.assertTrue(bot.date_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_demo/1"))

        # Bottom-to-top without keyword
        bot.date_auto_select_mode = bot.CONST_FROM_BOTTOM_TO_TOP
        self.driver.get(f"{self.base_url}/activity/game/26_demo")
        self.assertTrue(bot.date_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_demo/2"))

        # Modern button[data-href] without keyword must ignore header search-btn
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/activity/game/26_modern")
        self.assertTrue(bot.date_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_modern/10"))

        # Modern button[data-href] + keyword matching
        bot.date_keyword = "2026/12/11"
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/activity/game/26_modern")
        self.assertTrue(bot.date_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_modern/11"))

    def test_tixcraft_area_auto_select_and_refresh(self):
        # Keyword match with bottom-to-top picks B2
        bot.area_keyword = "$2800"
        bot.area_auto_select_mode = bot.CONST_FROM_BOTTOM_TO_TOP
        self.driver.get(f"{self.base_url}/ticket/area/26_demo/1")
        self.assertTrue(bot.area_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/b2"))

        # Non-matching keyword triggers refresh
        MockTicketingHandler.refresh_hits = 0
        bot.area_keyword = "$9999"
        self.driver.get(f"{self.base_url}/ticket/area/26_refresh")
        hits_before = MockTicketingHandler.refresh_hits
        self.assertFalse(bot.area_auto_select(self.driver.current_url))
        self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)

    def test_tixcraft_area_keyword_skipped_for_too_few_seats(self):
        # The keyword matches, but the row has one seat left while two are
        # wanted, so it must not be clicked.
        original_keyword = bot.area_keyword
        original_number = bot.ticket_number
        try:
            bot.area_keyword = "3880"
            bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
            bot.ticket_number = 2
            self.driver.get(f"{self.base_url}/ticket/area/26_left1")
            self.assertFalse(bot.area_auto_select(self.driver.current_url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_left1"))

            # The same row qualifies once only one ticket is wanted.
            bot.ticket_number = 1
            self.driver.get(f"{self.base_url}/ticket/area/26_left1")
            self.assertTrue(bot.area_auto_select(self.driver.current_url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/a1"))
        finally:
            bot.area_keyword = original_keyword
            bot.ticket_number = original_number

    def test_tixcraft_area_keyword_ignores_thousands_separator(self):
        # A keyword typed without the separator still matches a formatted row.
        original = bot.area_keyword
        try:
            bot.area_keyword = "3880"
            bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
            self.driver.get(f"{self.base_url}/ticket/area/26_comma")
            self.assertTrue(bot.area_auto_select(self.driver.current_url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/a1"))

            # A different price still does not match.
            bot.area_keyword = "3780"
            self.driver.get(f"{self.base_url}/ticket/area/26_comma")
            self.assertFalse(bot.area_auto_select(self.driver.current_url))
        finally:
            bot.area_keyword = original

    def test_tixcraft_area_multi_match_picks_most_seats_then_moves_on(self):
        original = (bot.area_keyword, bot.area_auto_select_mode, bot.ticket_number)
        try:
            bot.area_keyword = "3880, 2880"
            bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
            bot.ticket_number = "2"

            # Four areas sit under the 3880 label. B shows no remaining count,
            # so it ranks ahead of C (18 left) and A (2 left); D has one seat.
            self.driver.get(f"{self.base_url}/ticket/area/26_multi")
            self.assertTrue(bot.area_auto_select(self.driver.current_url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_multi/b"))

            # B turns out to be sold out on its ticket page: the bot returns
            # to the area page and must not walk straight back into B.
            self.assertFalse(bot.tixcraft_ticket_main(self.driver.current_url, False))
            self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_multi"))
            self.assertTrue(bot.area_auto_select(self.driver.current_url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_multi/c"))
        finally:
            bot.area_keyword, bot.area_auto_select_mode, bot.ticket_number = original

    def test_tixcraft_area_multi_match_retries_after_every_area_was_skipped(self):
        original = (bot.area_keyword, bot.area_auto_select_mode, bot.ticket_number)
        try:
            bot.area_keyword = "3880"
            bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
            bot.ticket_number = "2"
            self.driver.get(f"{self.base_url}/ticket/area/26_multi")
            url = self.driver.current_url

            # Every usable 3880 area is on cooldown, and there is no fallback
            # keyword: the cooldowns are dropped and the best one is retried.
            bot._tixcraft_active_area_skips(url)
            far = bot.time.time() + 3600
            bot._tixcraft_area_skip["until"] = {"id:m_a": far, "id:m_b": far, "id:m_c": far}

            self.assertTrue(bot.area_auto_select(url))
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_multi/b"))
            self.assertEqual(bot._tixcraft_area_skip["until"], {})
        finally:
            bot.area_keyword, bot.area_auto_select_mode, bot.ticket_number = original

    def test_tixcraft_date_not_on_sale_does_not_block_or_refresh(self):
        # With a configured future sale time the bot must neither block the
        # main loop nor hammer the page with refreshes.
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        original = bot.tixcraft_sale_time
        try:
            MockTicketingHandler.refresh_hits = 0
            self.driver.get(f"{self.base_url}/activity/game/26_no_sale_label")
            bot.tixcraft_sale_time = (
                datetime.datetime.now() + datetime.timedelta(hours=2)
            ).strftime("%Y/%m/%d %H:%M")
            hits_before = MockTicketingHandler.refresh_hits

            start = datetime.datetime.now()
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            elapsed = (datetime.datetime.now() - start).total_seconds()

            self.assertLess(elapsed, 1.0)
            self.assertEqual(MockTicketingHandler.refresh_hits, hits_before)

            # Once the configured sale time has passed the page is refreshed again.
            bot.tixcraft_sale_time = (
                datetime.datetime.now() - datetime.timedelta(minutes=5)
            ).strftime("%Y/%m/%d %H:%M")
            hits_before = MockTicketingHandler.refresh_hits
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)
        finally:
            bot.tixcraft_sale_time = original

    def test_tixcraft_configured_sale_time(self):
        original = bot.tixcraft_sale_time
        try:
            bot.tixcraft_sale_time = ""
            self.assertIsNone(bot._tixcraft_configured_sale_time())
            bot.tixcraft_sale_time = "2026/12/26 12:00"
            self.assertEqual(
                bot._tixcraft_configured_sale_time(),
                bot.datetime(2026, 12, 26, 12, 0, 0),
            )
            bot.tixcraft_sale_time = "not a time"
            self.assertIsNone(bot._tixcraft_configured_sale_time())
        finally:
            bot.tixcraft_sale_time = original

    def test_tixcraft_configured_sale_time_stops_refreshing(self):
        # A session page without any sale-time label falls back to
        # tixcraft.sale_time from settings.json.
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        original = bot.tixcraft_sale_time
        try:
            MockTicketingHandler.refresh_hits = 0
            self.driver.get(f"{self.base_url}/activity/game/26_no_sale_label")

            bot.tixcraft_sale_time = (
                datetime.datetime.now() + datetime.timedelta(hours=2)
            ).strftime("%Y/%m/%d %H:%M")
            hits_before = MockTicketingHandler.refresh_hits
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertEqual(MockTicketingHandler.refresh_hits, hits_before)

            # An empty setting keeps the previous refreshing behaviour.
            bot.tixcraft_sale_time = ""
            hits_before = MockTicketingHandler.refresh_hits
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)

            # A sale time that already passed also refreshes.
            bot.tixcraft_sale_time = (
                datetime.datetime.now() - datetime.timedelta(hours=1)
            ).strftime("%Y/%m/%d %H:%M")
            hits_before = MockTicketingHandler.refresh_hits
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)
        finally:
            bot.tixcraft_sale_time = original

    def test_tixcraft_sale_wait_refreshes_on_schedule(self):
        # A configured sale 30 seconds away falls into the 5-second tier: the
        # first call refreshes, an immediate second call does not.
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        original = bot.tixcraft_sale_time
        try:
            MockTicketingHandler.refresh_hits = 0
            self.driver.get(f"{self.base_url}/activity/game/26_no_sale_label")
            bot.tixcraft_sale_time = (
                datetime.datetime.now() + datetime.timedelta(seconds=30)
            ).strftime("%Y/%m/%d %H:%M:%S")
            hits_before = MockTicketingHandler.refresh_hits

            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            after_first = MockTicketingHandler.refresh_hits
            self.assertEqual(after_first, hits_before + 1)

            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertEqual(MockTicketingHandler.refresh_hits, after_first)
        finally:
            bot.tixcraft_sale_time = original

    def test_tixcraft_page_sale_time_is_ignored_without_setting(self):
        # A sale time advertised by the page must not arm the wait: only
        # tixcraft.sale_time does, so an unset value refreshes at full speed.
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        original = bot.tixcraft_sale_time
        try:
            bot.tixcraft_sale_time = ""
            MockTicketingHandler.refresh_hits = 0
            self.driver.get(f"{self.base_url}/activity/game/26_presale")
            hits_before = MockTicketingHandler.refresh_hits
            self.assertFalse(bot.date_auto_select(self.driver.current_url))
            self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)
        finally:
            bot.tixcraft_sale_time = original

    def test_tixcraft_area_without_zone_is_left_for_manual_control(self):
        MockTicketingHandler.refresh_hits = 0
        self.driver.get(f"{self.base_url}/ticket/area/26_nozone")
        hits_before = MockTicketingHandler.refresh_hits
        self.assertFalse(bot.area_auto_select(self.driver.current_url))
        # No silent refresh loop: the page may need manual control.
        self.assertEqual(MockTicketingHandler.refresh_hits, hits_before)
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_nozone"))

    def test_tixcraft_select_seat_mode_prefers_computer_seat(self):
        bot.tixcraft_auto_press_computer_seat = True
        bot._tixcraft_seat_mode_clicked["url"] = None
        self.driver.get(f"{self.base_url}/ticket/area/26_seatmode")
        self.assertTrue(bot.tixcraft_select_seat_mode(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-seat-mode');"),
            "computer",
        )

    def test_tixcraft_select_seat_mode_clicks_once_per_page(self):
        bot.tixcraft_auto_press_computer_seat = True
        bot._tixcraft_seat_mode_clicked["url"] = None
        self.driver.get(f"{self.base_url}/ticket/area/26_seatmode")
        self.assertTrue(bot.tixcraft_select_seat_mode(self.driver.current_url))
        # The main loop keeps calling this every 0.1s on the same page.
        self.assertFalse(bot.tixcraft_select_seat_mode(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-seat-clicks');"),
            "1",
        )

    def test_tixcraft_select_seat_mode_disabled(self):
        bot.tixcraft_auto_press_computer_seat = False
        bot._tixcraft_seat_mode_clicked["url"] = None
        self.driver.get(f"{self.base_url}/ticket/area/26_seatmode")
        self.assertFalse(bot.tixcraft_select_seat_mode(self.driver.current_url))
        self.assertIsNone(
            self.driver.execute_script("return document.body.getAttribute('data-seat-mode');")
        )
        bot.tixcraft_auto_press_computer_seat = True

    def test_tixcraft_select_seat_mode_ignores_ticket_page(self):
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        self.assertFalse(bot.tixcraft_select_seat_mode(self.driver.current_url))

    def test_tixcraft_ticket_page_without_select_is_left_for_manual_control(self):
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/no_select")
        self.assertFalse(bot.tixcraft_ticket_main(self.driver.current_url, False))
        self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/no_select"))

    def test_tixcraft_placeholder_options_are_not_treated_as_sold_out(self):
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/placeholder")
        select = self.driver.find_element("css selector", "select")
        self.assertFalse(bot._tixcraft_is_ticket_page_sold_out(select))

    def test_tixcraft_ticket_centres_confirm_and_waits_in_code_input(self):
        # With the CAPTCHA assist on or off, the confirm button ends up in the
        # middle of the screen, the cursor waits in the verification-code
        # input, and nothing is clicked.
        bot.auto_press_confirm_button_enabled = False
        bot.ticket_number = "2"
        original_assist = bot.captcha_assist_enabled
        original_ocr = bot.captcha_auto_ocr_enabled
        try:
            bot.captcha_auto_ocr_enabled = False
            cases = [(True, "tall"), (False, "tall"), (False, "tall_no_form_id")]
            for assist, page in cases:
                label = "assist=%s page=%s" % (assist, page)
                bot.captcha_assist_enabled = assist
                self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/{page}")
                self.assertTrue(bot.tixcraft_ticket_main(self.driver.current_url, False))

                state = self.driver.execute_script(
                    "var b = document.querySelector('form button').getBoundingClientRect();"
                    "return [document.activeElement.id, window.scrollY,"
                    " b.top + b.height / 2, window.innerHeight];"
                )
                active_id, scroll_y, button_middle, view_height = state
                self.assertEqual(active_id, "TicketForm_verifyCode", label)
                self.assertGreater(scroll_y, 0, label)
                self.assertLess(abs(button_middle - view_height / 2), 5, label)
                self.assertIsNone(
                    self.driver.execute_script("return document.body.getAttribute('data-confirmed');")
                )
        finally:
            bot.captcha_assist_enabled = original_assist
            bot.captcha_auto_ocr_enabled = original_ocr

    def test_tixcraft_ticket_fill_agree_and_focus_verify_code(self):
        bot.auto_press_confirm_button_enabled = False
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)

        selected_val = self.driver.execute_script(
            'return document.getElementById("TicketForm_ticketPrice_01").value;'
        )
        agree_checked = self.driver.execute_script(
            'return document.getElementById("TicketForm_agree").checked;'
        )
        active_id = self.driver.execute_script("return document.activeElement.id;")

        self.assertEqual(selected_val, "2")
        self.assertTrue(agree_checked)
        self.assertEqual(active_id, "TicketForm_verifyCode")

        # Fallback to "1" when requested ticket_number exceeds available options,
        # and do not uncheck an already-checked agree checkbox.
        bot.ticket_number = "4"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/limited")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)
        self.assertEqual(
            self.driver.execute_script('return document.getElementById("TicketForm_ticketPrice_02").value;'),
            "1",
        )
        self.assertTrue(
            self.driver.execute_script('return document.getElementById("TicketForm_agree").checked;')
        )

    def _reset_tixcraft_confirm_state(self):
        bot._tixcraft_confirm_state.update(
            {
                "url": None,
                "code": None,
                "count": 0,
                "warned": False,
                "cap_warned": False,
                "refill_count": 0,
                "refill_warned": False,
            }
        )

    def _fill_verify_code(self, code):
        self.driver.execute_script(
            'document.getElementById("TicketForm_verifyCode").value = arguments[0];',
            code,
        )

    def _confirmed_count(self):
        return self.driver.execute_script("return document.body.getAttribute('data-confirmed');")

    def test_tixcraft_ticket_main_auto_presses_confirm_button(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        self._fill_verify_code("AB12")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)
        self.assertEqual(self._confirmed_count(), "1")

    def test_tixcraft_ticket_main_does_not_press_confirm_without_code(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)
        self.assertIsNone(self._confirmed_count())

    def test_tixcraft_ticket_main_presses_confirm_once_after_manual_code(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)
        self.assertIsNone(self._confirmed_count())

        # The user types the code while the bot keeps watching the field.
        self._fill_verify_code("AB12")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, editing)
        self.assertTrue(editing)
        self.assertEqual(self._confirmed_count(), "1")

        # The same code must not be submitted again on the next loop.
        bot.tixcraft_ticket_main(self.driver.current_url, editing)
        self.assertEqual(self._confirmed_count(), "1")

    def test_tixcraft_ticket_main_refills_after_form_reset(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self._fill_verify_code("AB12")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, editing)
        self.assertEqual(self._confirmed_count(), "1")

        # Simulate a rejected submit: the page comes back with quantity 0,
        # an unchecked agreement box and a new, empty verification code.
        self.driver.execute_script(
            'document.getElementById("TicketForm_ticketPrice_01").value = "0";'
            'document.getElementById("TicketForm_agree").checked = false;'
            'document.getElementById("TicketForm_verifyCode").value = "";'
        )
        editing = bot.tixcraft_ticket_main(self.driver.current_url, True)
        self.assertTrue(editing)
        self.assertEqual(
            self.driver.execute_script('return document.getElementById("TicketForm_ticketPrice_01").value;'),
            "2",
        )
        self.assertTrue(
            self.driver.execute_script('return document.getElementById("TicketForm_agree").checked;')
        )
        # Still no code, so nothing is submitted again.
        self.assertEqual(self._confirmed_count(), "1")

        self._fill_verify_code("CD34")
        bot.tixcraft_ticket_main(self.driver.current_url, editing)
        self.assertEqual(self._confirmed_count(), "2")

    def test_tixcraft_ticket_main_stops_refilling_after_cap(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = False
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertTrue(editing)

        # The page keeps resetting the quantity; refills must stop so the
        # CAPTCHA prompt is not re-opened on every loop.
        for _ in range(bot.TIXCRAFT_MAX_FORM_REFILL_PER_URL + 3):
            self.driver.execute_script(
                'document.getElementById("TicketForm_ticketPrice_01").value = "0";'
            )
            editing = bot.tixcraft_ticket_main(self.driver.current_url, editing)
        self.assertEqual(
            bot._tixcraft_confirm_state["refill_count"],
            bot.TIXCRAFT_MAX_FORM_REFILL_PER_URL,
        )

    def test_tixcraft_ticket_main_stops_auto_confirm_after_cap(self):
        self._reset_tixcraft_confirm_state()
        bot.auto_press_confirm_button_enabled = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/a1")
        bot._tixcraft_confirm_state.update(
            {"url": self.driver.current_url, "count": bot.TIXCRAFT_MAX_AUTO_CONFIRM_PER_URL}
        )
        self._fill_verify_code("EF56")
        bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertIsNone(self._confirmed_count())

    def test_tixcraft_parse_area_remaining(self):
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 4800 已售完"), 0)
        self.assertEqual(bot._tixcraft_parse_area_remaining("Section A Sold Out"), 0)
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 剩餘 0"), 0)
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 4800 剩餘 1"), 1)
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 剩餘3張"), 3)
        self.assertEqual(bot._tixcraft_parse_area_remaining("Floor 2 seats remaining"), 2)
        self.assertIsNone(bot._tixcraft_parse_area_remaining("A1 Zone $3800"))
        self.assertIsNone(bot._tixcraft_parse_area_remaining("搖滾A區 4800 熱賣中"))
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 剩餘：1"), 1)
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 剩餘 ： 2 張"), 2)
        self.assertEqual(bot._tixcraft_parse_area_remaining("搖滾A區 剩餘座位不足"), 0)

    def test_tixcraft_area_auto_select_skips_soldout_and_insufficient(self):
        bot.area_keyword = ""
        bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM

        # Need 2 tickets -> skip 已售完, soldout class, hidden, and 剩餘 1; pick 特區D (剩餘 5).
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/area/26_variants")
        self.assertTrue(bot.area_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/ok"))

        # Need 1 ticket -> 特區C (剩餘 1) is eligible.
        bot.ticket_number = "1"
        self.driver.get(f"{self.base_url}/ticket/area/26_variants")
        self.assertTrue(bot.area_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/one"))
        bot.ticket_number = "2"

    def test_tixcraft_auto_pauses_on_order_page(self):
        # Reaching the order page means the ticket is secured: the bot pauses
        # itself there. It is the normal pause, so resuming brings the bot back,
        # and the same page must not pause it a second time.
        bot._tixcraft_auto_paused["url"] = None
        try:
            order_url = "https://tixcraft.com/ticket/order/26_demo/1"
            self.assertTrue(bot._tixcraft_auto_pause_on_handover(order_url))
            self.assertTrue(bot.is_bot_paused())

            # Resuming while still on the order page must not pause again.
            bot.set_bot_paused(False)
            self.assertFalse(bot._tixcraft_auto_pause_on_handover(order_url))
            self.assertFalse(bot.is_bot_paused())

            # After resuming, the bot acts on tixcraft pages again.
            bot.area_keyword = ""
            bot.ticket_number = "2"
            bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
            self.driver.get(f"{self.base_url}/ticket/area/26_demo/1")
            bot._dispatch_site_url("https://tixcraft.com/ticket/area/26_demo/1", False, -1)
            self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/a1"))
        finally:
            bot.set_bot_paused(False)
            bot._tixcraft_auto_paused["url"] = None

    def test_tixcraft_area_click_escalates_to_script_click(self):
        # A plain click can be accepted without moving the page. The bot has to
        # notice that and retry with a script click instead of looping forever.
        bot.area_keyword = ""
        bot.ticket_number = "2"
        bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/ticket/area/26_stuck_click")
        self.assertTrue(bot.area_auto_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/ticket/ticket/26_demo/a1"))

    def test_tixcraft_area_click_stops_after_repeated_failures(self):
        # When no click moves the page the bot must stop clicking and leave the
        # page for manual control instead of hammering it.
        bot.area_keyword = ""
        bot.ticket_number = "2"
        bot.area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/ticket/area/26_dead_click")
        url = self.driver.current_url

        for _ in range(bot.TIXCRAFT_MAX_AREA_CLICK_FAILURES_PER_URL):
            self.assertFalse(bot.area_auto_select(url))

        clicks_after_cap = int(
            self.driver.execute_script(
                "return parseInt(document.body.getAttribute('data-clicks') || '0', 10);"
            )
        )
        self.assertGreater(clicks_after_cap, 0)

        # Further calls must not click again.
        self.assertFalse(bot.area_auto_select(url))
        self.assertEqual(
            clicks_after_cap,
            int(
                self.driver.execute_script(
                    "return parseInt(document.body.getAttribute('data-clicks') || '0', 10);"
                )
            ),
        )

    def test_tixcraft_ticket_main_zero_select_goes_back_without_captcha(self):
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/ticket/area/26_demo/1")
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/zero_select")
        with patch.object(bot, "captcha_assist_enabled", True), \
             patch.object(bot, "_run_captcha_assist") as mock_assist:
            editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
            self.assertFalse(editing)
            mock_assist.assert_not_called()
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_demo/1"))

    def test_tixcraft_ticket_main_soldout_clicks_area_link(self):
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/soldout_link")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertFalse(editing)
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_demo/1"))

    def test_tixcraft_ticket_main_soldout_falls_back_to_history_back(self):
        self.driver.get(f"{self.base_url}/ticket/area/26_demo/1")
        self.driver.get(f"{self.base_url}/ticket/ticket/26_demo/soldout_nolink")
        editing = bot.tixcraft_ticket_main(self.driver.current_url, False)
        self.assertFalse(editing)
        self.assertTrue(self.driver.current_url.endswith("/ticket/area/26_demo/1"))

    def test_fami_bottom_to_top(self):
        bot.date_keyword = ""
        bot.date_auto_select_mode = bot.CONST_FROM_BOTTOM_TO_TOP
        self.driver.get(f"{self.base_url}/fami")
        bot.fami_date_auto_select(self.driver.current_url)
        clicked = self.driver.execute_script("return document.body.getAttribute('data-clicked');")
        self.assertEqual(clicked, "d2")

    def test_kham_product_detail_clicks_buy(self):
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_.aspx")
        self.assertTrue(bot.kham_product_detail(self.driver.current_url))
        # #GO_BUY2 (立即購票) is preferred over #GO_BUY (我要購票).
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-buy');"),
            "2",
        )

    def test_kham_date_select_modes_and_keyword(self):
        bot.kham_date_keyword = ""
        bot.kham_date_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_00.aspx")
        self.assertTrue(bot.kham_date_select(self.driver.current_url))
        self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-date');"), "d1")

        bot.kham_date_auto_select_mode = bot.CONST_FROM_BOTTOM_TO_TOP
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_00.aspx")
        self.assertTrue(bot.kham_date_select(self.driver.current_url))
        self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-date');"), "d2")

        bot.kham_date_keyword = "02/28"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_00.aspx")
        self.assertTrue(bot.kham_date_select(self.driver.current_url))
        self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-date');"), "d2")
        bot.kham_date_keyword = ""

    def test_kham_area_select_skips_soldout_and_keyword(self):
        bot.kham_area_keyword = ""
        bot.kham_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_.aspx")
        self.assertTrue(bot.kham_area_select(self.driver.current_url))
        # First available area (sold-out row is skipped).
        self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-area');"), "AREA_A")

        bot.kham_area_keyword = "平面特"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_.aspx")
        self.assertTrue(bot.kham_area_select(self.driver.current_url))
        self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-area');"), "AREA_B")

        # Non-matching keyword returns False without clicking.
        bot.kham_area_keyword = "不存在區"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_.aspx")
        self.assertFalse(bot.kham_area_select(self.driver.current_url))
        bot.kham_area_keyword = ""

    def test_kham_quantity_selects_ticket_type(self):
        # Disable CAPTCHA assist so the test does not wait for a #chk_pic image.
        with patch.object(bot, "captcha_assist_enabled", False), patch.object(bot, "captcha_auto_ocr_enabled", False):
            bot.kham_area_keyword = ""
            self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
            self.assertTrue(bot.kham_quantity(self.driver.current_url))
            self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-type');"), "t1")

            bot.kham_area_keyword = "身障"
            self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
            self.assertTrue(bot.kham_quantity(self.driver.current_url))
            self.assertEqual(self.driver.execute_script("return document.body.getAttribute('data-kham-type');"), "t2")
            bot.kham_area_keyword = ""

    def test_kham_quantity_invokes_captcha_assist(self):
        bot.kham_area_keyword = ""
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        with patch.object(bot, "captcha_assist_enabled", True), patch.object(bot, "captcha_auto_ocr_enabled", False), \
             patch.object(bot, "_kham_captcha_input_empty", return_value=True), \
             patch.object(bot, "_run_kham_captcha_assist", return_value=True) as mock_assist:
            bot.kham_quantity(self.driver.current_url)
            mock_assist.assert_called_once_with(bot.driver)

    def test_kham_quantity_skips_captcha_when_input_not_empty(self):
        bot.kham_area_keyword = ""
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        with patch.object(bot, "captcha_assist_enabled", True), patch.object(bot, "captcha_auto_ocr_enabled", False), \
             patch.object(bot, "_kham_captcha_input_empty", return_value=False), \
             patch.object(bot, "_run_kham_captcha_assist") as mock_assist:
            bot.kham_quantity(self.driver.current_url)
            mock_assist.assert_not_called()

    def test_kham_seat_select_picks_available_seats(self):
        bot.kham_auto_select_seat = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        self.assertTrue(bot.kham_seat_select(self.driver.current_url))
        # Only two seats should be selected, and they should be consecutive (連號)
        # in the same 排: row 11 seats 10 and 11, even though row 10 appears
        # first in the DOM and its seats (12, 14) are not consecutive.
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('SELECT_COUNT').textContent;"),
            "2",
        )
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-seats');"),
            "r11-10,r11-11",
        )
        # Re-running must not over-select beyond ticket_number.
        self.assertFalse(bot.kham_seat_select(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('SELECT_COUNT').textContent;"),
            "2",
        )

    def test_kham_seat_select_skips_when_disabled(self):
        bot.kham_auto_select_seat = False
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        self.assertFalse(bot.kham_seat_select(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('SELECT_COUNT').textContent;"),
            "0",
        )

    def test_kham_seat_select_respects_already_selected(self):
        bot.kham_auto_select_seat = True
        bot.ticket_number = "3"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        # Simulate one seat already selected.
        self.driver.execute_script(
            "var t=document.querySelector('#TBL td.empty'); t.className='empty selected up';"
            "document.getElementById('SELECT_COUNT').textContent='1';"
        )
        self.assertTrue(bot.kham_seat_select(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('SELECT_COUNT').textContent;"),
            "3",
        )

    def test_kham_add_cart_presses_when_ready(self):
        bot.kham_auto_press_add_cart = True
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        # Fill seats, captcha and login so the cart button can be pressed.
        self.driver.execute_script(
            "document.getElementById('SELECT_COUNT').textContent='2';"
            "document.getElementById('CHK').value='ABCD';"
            "document.getElementById('LOGIN_ID').value='user';"
            "document.getElementById('LOGIN_PWD').value='pass';"
        )
        self.assertTrue(bot.kham_add_cart(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-cart');"),
            "1",
        )

    def test_kham_add_cart_requires_seat_captcha_and_login(self):
        bot.kham_auto_press_add_cart = True
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")

        # No seat selected -> no press.
        self.assertFalse(bot.kham_add_cart(self.driver.current_url))

        # Seat selected but captcha empty -> no press.
        self.driver.execute_script(
            "document.getElementById('SELECT_COUNT').textContent='2';"
            "document.getElementById('LOGIN_ID').value='user';"
            "document.getElementById('LOGIN_PWD').value='pass';"
        )
        self.assertFalse(bot.kham_add_cart(self.driver.current_url))

        # Captcha filled but login empty -> no press.
        self.driver.execute_script(
            "document.getElementById('CHK').value='ABCD';"
            "document.getElementById('LOGIN_ID').value='';"
            "document.getElementById('LOGIN_PWD').value='';"
        )
        self.assertFalse(bot.kham_add_cart(self.driver.current_url))
        self.assertIsNone(
            self.driver.execute_script("return document.body.getAttribute('data-kham-cart');")
        )

    def test_kham_add_cart_skips_when_disabled(self):
        bot.kham_auto_press_add_cart = False
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_.aspx")
        self.driver.execute_script(
            "document.getElementById('SELECT_COUNT').textContent='2';"
            "document.getElementById('CHK').value='ABCD';"
            "document.getElementById('LOGIN_ID').value='user';"
            "document.getElementById('LOGIN_PWD').value='pass';"
        )
        self.assertFalse(bot.kham_add_cart(self.driver.current_url))
        self.assertIsNone(
            self.driver.execute_script("return document.body.getAttribute('data-kham-cart');")
        )

    def test_kham_choice_page_sets_computer_seat_and_selects_area(self):
        bot.kham_auto_press_computer_seat = True
        bot.kham_area_auto_select_enable = True
        bot.kham_area_keyword = ""
        bot.kham_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_000.aspx")
        self.assertTrue(bot.kham_choice_page(self.driver.current_url))
        # buyC set to 2 (電腦配位).
        self.assertEqual(self.driver.execute_script("return buyC;"), 2)
        # First available 票區 selected (sold-out row skipped).
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-area');"),
            "AREA_A",
        )

    def test_kham_choice_page_keeps_self_when_computer_disabled(self):
        bot.kham_auto_press_computer_seat = False
        bot.kham_area_auto_select_enable = True
        bot.kham_area_keyword = ""
        bot.kham_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_000.aspx")
        self.assertTrue(bot.kham_choice_page(self.driver.current_url))
        # buyC stays 1 (自行選位, the page default).
        self.assertEqual(self.driver.execute_script("return buyC;"), 1)

    def test_kham_computer_seat_fills_amount_and_adds_cart(self):
        bot.kham_auto_press_add_cart = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_001.aspx")
        with patch.object(bot, "captcha_assist_enabled", False), patch.object(bot, "captcha_auto_ocr_enabled", False):
            self.driver.execute_script(
                "document.getElementById('CHK').value='ABCD';"
                "document.getElementById('LOGIN_ID').value='user';"
                "document.getElementById('LOGIN_PWD').value='pass';"
            )
            self.assertTrue(bot.kham_computer_seat(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('AMOUNT').value;"),
            "2",
        )
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-cart');"),
            "1",
        )

    def test_kham_computer_seat_fills_amount_but_waits_for_fields(self):
        bot.kham_auto_press_add_cart = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_001.aspx")
        with patch.object(bot, "captcha_assist_enabled", False), patch.object(bot, "captcha_auto_ocr_enabled", False):
            # Quantity gets filled, but without captcha/login the cart is not pressed.
            self.assertFalse(bot.kham_computer_seat(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.getElementById('AMOUNT').value;"),
            "2",
        )
        self.assertIsNone(
            self.driver.execute_script("return document.body.getAttribute('data-kham-cart');")
        )

    def test_kham_computer_seat_invokes_captcha_assist(self):
        bot.kham_auto_press_add_cart = False
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_001.aspx")
        with patch.object(bot, "captcha_assist_enabled", True), patch.object(bot, "captcha_auto_ocr_enabled", False), \
             patch.object(bot, "_kham_captcha_input_empty", return_value=True), \
             patch.object(bot, "_run_kham_captcha_assist", return_value=True) as mock_assist:
            bot.kham_computer_seat(self.driver.current_url)
            mock_assist.assert_called_once_with(bot.driver)

    def test_kham_parse_available_count(self):
        self.assertEqual(bot._kham_parse_available_count("已售完"), 0)
        self.assertEqual(bot._kham_parse_available_count("完售"), 0)
        self.assertEqual(bot._kham_parse_available_count("暫無空位"), 0)
        self.assertEqual(bot._kham_parse_available_count("已額滿"), 0)
        self.assertEqual(bot._kham_parse_available_count("0"), 0)
        self.assertEqual(bot._kham_parse_available_count("0張"), 0)
        self.assertEqual(bot._kham_parse_available_count("--"), 0)
        self.assertEqual(bot._kham_parse_available_count("1"), 1)
        self.assertEqual(bot._kham_parse_available_count("20"), 20)
        self.assertEqual(bot._kham_parse_available_count("剩餘 5 張"), 5)
        self.assertIsNone(bot._kham_parse_available_count("熱賣中"))
        self.assertIsNone(bot._kham_parse_available_count(""))

    def test_kham_area_select_skips_zero_and_insufficient_seats(self):
        bot.kham_area_keyword = ""
        bot.kham_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM

        # Need 2 tickets -> skip lowercase soldout, 0, 暫無空位, AND 1-seat row; pick AREA_OK (5).
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_variants.aspx")
        self.assertTrue(bot.kham_area_select(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-area');"),
            "AREA_OK",
        )

        # Need 1 ticket -> AREA_ONE (1 seat) is now eligible.
        bot.ticket_number = "1"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_variants.aspx")
        self.assertTrue(bot.kham_area_select(self.driver.current_url))
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-kham-area');"),
            "AREA_ONE",
        )
        bot.ticket_number = "2"

    def test_kham_area_select_refreshes_when_all_sold_out(self):
        bot.kham_area_keyword = ""
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_all_soldout.aspx")
        with patch.object(self.driver, "refresh", wraps=self.driver.refresh) as mock_refresh:
            self.assertFalse(bot.kham_area_select(self.driver.current_url))
            mock_refresh.assert_called_once()

    def test_kham_seat_page_sold_out_goes_back_via_history(self):
        bot.kham_auto_select_seat = True
        bot.ticket_number = "2"
        # Navigate from area list -> sold-out seat page.
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_.aspx")
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_soldout.aspx")
        self.assertTrue(bot._kham_is_seat_page_sold_out())
        self.assertFalse(bot.kham_seat_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/application/UTK02/UTK0204_.aspx"))

    def test_kham_seat_page_sold_out_clicks_in_page_back_button(self):
        bot.kham_auto_select_seat = True
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_soldout_btn.aspx")
        self.assertTrue(bot._kham_is_seat_page_sold_out())
        self.assertFalse(bot.kham_seat_select(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/application/UTK02/UTK0204_.aspx"))

    def test_kham_seat_page_legend_does_not_false_positive(self):
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_legend.aspx")
        self.assertFalse(bot._kham_is_seat_page_sold_out())

    def test_kham_computer_seat_sold_out_goes_back_without_captcha(self):
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_000.aspx")
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_001_soldout.aspx")
        with patch.object(bot, "captcha_assist_enabled", True), \
             patch.object(bot, "_run_kham_captcha_assist") as mock_assist:
            self.assertFalse(bot.kham_computer_seat(self.driver.current_url))
            mock_assist.assert_not_called()
        self.assertTrue(self.driver.current_url.endswith("/application/UTK02/UTK0201_000.aspx"))

    def test_kham_computer_seat_zero_select_goes_back(self):
        bot.ticket_number = "2"
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_000.aspx")
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0201_001_zero_select.aspx")
        self.assertTrue(bot._kham_is_computer_seat_page_sold_out())
        self.assertFalse(bot.kham_computer_seat(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/application/UTK02/UTK0201_000.aspx"))

    def test_kham_handle_sold_out_dialog_dismisses_and_goes_back(self):
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0204_.aspx")
        self.driver.get(f"{self.base_url}/application/UTK02/UTK0205_dialog_soldout.aspx")
        # Pass a UTK0205_.aspx URL so _kham_handle_sold_out_dialog also navigates back.
        self.assertTrue(bot._kham_handle_sold_out_dialog("https://kham.com.tw/application/UTK02/UTK0205_.aspx"))
        self.assertTrue(self.driver.current_url.endswith("/application/UTK02/UTK0204_.aspx"))

    def test_kham_handle_sold_out_dialog_ignores_checkout_prompt(self):
        driver = MagicMock()
        el = MagicMock()
        el.is_displayed.return_value = True
        el.text = "請於10分鐘內完成結帳"
        driver.find_element.return_value = el
        with patch.object(bot, "driver", driver):
            self.assertFalse(bot._kham_handle_sold_out_dialog("https://kham.com.tw/application/UTK02/UTK0205_.aspx"))
            driver.back.assert_not_called()

    def test_urbtix_and_cityline_area_select_modes(self):
        bot.kktix_area_keyword = ""
        bot.kktix_area_auto_select_mode = bot.CONST_FROM_BOTTOM_TO_TOP

        self.driver.get(f"{self.base_url}/urbtix")
        self.assertTrue(bot.urbtix_area_auto_select(self.driver.current_url))
        selected = self.driver.execute_script(
            'return document.querySelector("input[name=pz]:checked").value;'
        )
        self.assertEqual(selected, "B")

        self.driver.get(f"{self.base_url}/cityline")
        self.assertTrue(bot.cityline_area_auto_select(self.driver.current_url))
        selected = self.driver.execute_script(
            'return document.querySelector("input[name=cl]:checked").value;'
        )
        self.assertEqual(selected, "2")

    def test_kktix_event_redirect(self):
        self.driver.get(f"{self.base_url}/events/demo-concert")
        self.assertTrue(bot.kktix_event_redirect(self.driver.current_url))
        self.assertTrue(self.driver.current_url.endswith("/events/demo-concert/registrations/new"))

    def test_kktix_priority_keyword_exclude_and_next_step(self):
        bot.ticket_number = "2"
        bot.auto_fill_ticket_number = True
        bot.auto_press_next_step_button = True
        bot.kktix_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        bot.kktix_area_keyword = "不存在區, VIP, $2800"
        bot.kktix_area_exclude_keyword = "身障, 輪椅"

        self.driver.get(f"{self.base_url}/events/demo-concert/registrations/new")
        bot.kktix_reg_new(self.driver.current_url, -1)

        # Should exclude "VIP 身障區", select "VIP 搖滾區", agree terms, and click Next Step.
        self.assertTrue(self.driver.current_url.endswith("/events/demo-concert/registrations/confirm"))

    def test_kktix_soldout_refreshes_even_with_terms_checkbox(self):
        MockTicketingHandler.refresh_hits = 0
        bot.kktix_area_keyword = ""
        bot.kktix_area_exclude_keyword = ""
        self.driver.get(f"{self.base_url}/events/kktix-soldout/registrations/new")
        hits_before = MockTicketingHandler.refresh_hits
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)

    def test_kktix_plus_button_fallback(self):
        bot.ticket_number = "2"
        bot.auto_fill_ticket_number = True
        bot.auto_press_next_step_button = True
        bot.kktix_area_keyword = ""
        bot.kktix_area_exclude_keyword = ""

        self.driver.get(f"{self.base_url}/events/kktix-plus/registrations/new")
        bot.kktix_reg_new(self.driver.current_url, -1)

        self.assertEqual(
            self.driver.execute_script('return document.getElementById("qty_plus").value;'),
            "2",
        )
        self.assertTrue(
            self.driver.execute_script('return document.getElementById("person_agree_terms").checked;')
        )
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-next');"),
            "clicked",
        )

    def test_kktix_pauses_and_focuses_on_human_verification(self):
        bot.ticket_number = "2"
        bot.auto_fill_ticket_number = True
        bot.auto_press_next_step_button = True
        bot.kktix_area_keyword = ""
        bot.kktix_area_exclude_keyword = ""

        self.driver.get(f"{self.base_url}/events/kktix-verify/registrations/new")
        bot.kktix_reg_new(self.driver.current_url, -1)

        # Ticket quantity and terms are filled, verification input is focused, and Next Step is NOT auto-clicked.
        self.assertEqual(
            self.driver.execute_script('return document.getElementById("qty_verify").value;'),
            "2",
        )
        self.assertTrue(
            self.driver.execute_script('return document.getElementById("person_agree_terms").checked;')
        )
        self.assertEqual(
            self.driver.execute_script("return document.activeElement.id;"),
            "custom_captcha_input",
        )
        self.assertIsNone(
            self.driver.execute_script("return document.body.getAttribute('data-next');")
        )

        # Subsequent loop ticks must not steal focus back if user focuses another input.
        self.driver.execute_script('document.getElementById("qty_verify").focus();')
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertEqual(
            self.driver.execute_script("return document.activeElement.id;"),
            "qty_verify",
        )

    def test_kktix_comma_price_hidden_row_hidden_next_and_cooldown(self):
        bot.ticket_number = "2"
        bot.auto_fill_ticket_number = True
        bot.auto_press_next_step_button = True
        bot.kktix_area_auto_select_mode = bot.CONST_FROM_TOP_TO_BOTTOM
        bot.kktix_area_keyword = "$3800"
        bot.kktix_area_exclude_keyword = ""

        self.driver.get(f"{self.base_url}/events/kktix-comma-hidden/registrations/new")
        bot.kktix_reg_new(self.driver.current_url, -1)

        self.assertEqual(
            self.driver.execute_script('return document.getElementById("qty_visible").value;'),
            "2",
        )
        self.assertEqual(
            self.driver.execute_script("return document.body.getAttribute('data-next');"),
            "visible_clicked",
        )
        self.assertEqual(
            self.driver.execute_script("return window._clicks;"),
            1,
        )

        # Immediate second tick while still on /registrations/new must respect click cooldown.
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertEqual(
            self.driver.execute_script("return window._clicks;"),
            1,
        )

        # Case-insensitive keyword ("vip") also matches "VIP 搖滾區 TWD$3,800".
        bot.kktix_area_keyword = "vip"
        self.driver.get(f"{self.base_url}/events/kktix-comma-hidden/registrations/new")
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertEqual(
            self.driver.execute_script('return document.getElementById("qty_visible").value;'),
            "2",
        )

    def test_kktix_exclude_only_refreshes_when_only_excluded_available(self):
        MockTicketingHandler.refresh_hits = 0
        bot.auto_fill_ticket_number = True
        bot.kktix_area_keyword = ""
        bot.kktix_area_exclude_keyword = "身障, 輪椅"

        self.driver.get(f"{self.base_url}/events/kktix-only-excluded/registrations/new")
        hits_before = MockTicketingHandler.refresh_hits
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertGreater(MockTicketingHandler.refresh_hits, hits_before)

    def test_kktix_login_required_pauses_auto_refresh(self):
        MockTicketingHandler.refresh_hits = 0
        bot.kktix_area_keyword = ""
        bot.kktix_area_exclude_keyword = ""

        self.driver.get(f"{self.base_url}/events/kktix-login-required/registrations/new")
        hits_before = MockTicketingHandler.refresh_hits
        bot.kktix_reg_new(self.driver.current_url, -1)
        self.assertEqual(MockTicketingHandler.refresh_hits, hits_before)

    def test_cloudflare_challenge_detection(self):
        self.driver.get(f"{self.base_url}/cf-challenge")
        self.assertTrue(bot.is_cloudflare_challenge_page(self.driver.current_url))

        self.driver.get(f"{self.base_url}/events/demo-concert")
        self.assertFalse(bot.is_cloudflare_challenge_page(self.driver.current_url))

        # A bare 請稍候 title is also used by ordinary waiting pages and must
        # not pause the bot on its own.
        self.driver.get(f"{self.base_url}/waiting-page")
        self.assertFalse(bot.is_cloudflare_challenge_page(self.driver.current_url))

        # ... but it is Cloudflare when the page carries a challenge marker.
        self.driver.get(f"{self.base_url}/cf-challenge-zh")
        self.assertTrue(bot.is_cloudflare_challenge_page(self.driver.current_url))


if __name__ == "__main__":
    unittest.main()
