# tixcraft_bot
maxbot(Max的搶票機器人) help you quickly buy your tickets

# binary download
https://github.com/max32002/tixcraft_bot/releases

# how to use
https://max-everyday.com/2018/03/tixcraft-bot/

# demo
https://youtu.be/U6xGBofx-O8

# how to execute source code (Python 3.12 + Selenium 4, managed with uv)

> **One-click shortcut**: You can run `.\setup.ps1` (or double-click `setup.bat`) on Windows, or `chmod +x setup.sh && ./setup.sh` on macOS / Linux to automatically perform Steps 1 and 2 below.

1. **Install `uv`** (skip if already installed):
   - **Windows (PowerShell)**:
     ```powershell
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
     *(Restart your terminal after installation, or run `$env:Path = "$HOME\.local\bin;$env:Path"` in the current session.)*
   - **macOS / Linux**:
     ```bash
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
   Verify installation:
   ```bash
   uv --version
   ```

2. **Sync Python 3.12 & locked dependencies** (creates `.venv` from `pyproject.toml` and `uv.lock`; automatically downloads Python 3.12 if missing):
   ```bash
   uv sync --locked
   ```

3. **WebDriver setup**:
   - Selenium 4's built-in **Selenium Manager** automatically downloads and manages `chromedriver` / `geckodriver` when no local binary is present.
   - Optional: if you prefer a local driver binary, place `chromedriver` / `chromedriver.exe` (or `geckodriver` / `geckodriver.exe`) inside the `webdriver/` folder.

4. **Launch settings GUI or run directly**:
   ```bash
   uv run settings.py
   # or run directly using settings.json:
   uv run chrome_tixcraft.py
   ```
   *(Legacy fallback without `uv`: `pip install -r requirements.txt` and `python3 settings.py` / `python3 chrome_tixcraft.py`.)*

# attach to an already-open Chrome (skip the Cloudflare loop)
If the Chrome that the bot launches keeps getting stuck on the Cloudflare challenge, you can open Chrome yourself, log in / pass Cloudflare manually, and then let the bot take over that same window:

> **GUI shortcut (`settings.py`)**: Select `https://kktix.com`, `https://tixcraft.com` or `https://kham.com.tw/` and click **`Open Browser`** — it automatically pauses the bot, fills `127.0.0.1:9222`, and launches Chrome with a dedicated profile. Once you finish logging in, click **`Run`** (or **`Resume`** if the bot is already running) to hand control back to the bot. Or skip `Open Browser` and click **`Run`** directly to launch a fresh browser.

1. Quit the bot (and any Chrome it launched).
2. Start Chrome from a terminal with remote debugging enabled. **You must pass a dedicated `--user-data-dir`** (modern Chrome refuses to open port `9222` on the default user profile or merges into an existing normal Chrome window):
   - **Windows (PowerShell, recommended — runs in background)**:
     ```powershell
     Start-Process "C:\Program Files\Google\Chrome\Application\chrome.exe" -ArgumentList @(
       "--remote-debugging-port=9222",
       "--user-data-dir=$HOME\tixcraft-chrome-profile"
     )
     ```
   - **Windows (CMD)**:
     ```cmd
     start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%USERPROFILE%\tixcraft-chrome-profile"
     ```
   - **macOS**:
     ```bash
     "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
       --remote-debugging-port=9222 \
       --user-data-dir="$HOME/tixcraft-chrome-profile"
     ```
   - **Linux**:
     ```bash
     google-chrome \
       --remote-debugging-port=9222 \
       --user-data-dir="$HOME/tixcraft-chrome-profile"
     ```
   - **Verify port `9222` is listening** (should return JSON containing `Browser` and `webSocketDebuggerUrl`):
     ```powershell
     # Windows (PowerShell)
     Invoke-RestMethod http://127.0.0.1:9222/json/version
     ```
     ```bash
     # macOS / Linux
     curl -s http://127.0.0.1:9222/json/version
     ```
3. In that Chrome window, open your target site (e.g. `https://tixcraft.com`, `https://kktix.com` or `https://kham.com.tw/`), log in if needed and solve any Cloudflare challenge manually. *(Your login session and cookies are preserved in `tixcraft-chrome-profile` for future runs.)*
4. Set `browser_debug_address` in `settings.json` to `127.0.0.1:9222` (or fill in the "Attach Chrome (debug addr)" field in `settings.py`), then run:
   ```bash
   uv run chrome_tixcraft.py
   ```
   The bot attaches to the Chrome window you already opened and keeps the page you are on (it only navigates to `homepage` if the tab is blank), so your Cloudflare cookie / login session is preserved.

Leave `browser_debug_address` empty (`""`) to go back to the default behaviour of launching a fresh Chrome.

# verification / tests
```bash
uv run python -m unittest discover -s tests -v
```

# build standalone app (PyInstaller `--onedir`)
To package the GUI (`settings`) and bot (`chrome_tixcraft`) into a self-contained `dist/tixcraft_bot/` folder that runs on machines without Python or `uv` installed (only Google Chrome is required):
```powershell
# Windows (PowerShell)
.\build.ps1
```
```bash
# macOS / Linux
chmod +x build.sh && ./build.sh
```
Zip and share the generated `dist/tixcraft_bot/` directory; users can launch `settings.exe` (`./settings` on macOS/Linux) directly.

# scope & notes
- This tool automates page navigation, date/area selection, ticket quantity selection, and agreement controls based on `settings.json`.
- **Tixcraft (拓元)**: on area pages (`/ticket/area/...`), skips hidden/disabled/sold-out area links and areas whose advertised remaining count (e.g. `剩餘 1`) is smaller than `ticket_number`, refreshing automatically when no matching area is available. `tixcraft.area_auto_select.area_keyword` takes comma-separated priority keywords (e.g. `3880, 2880`), matched against each link's text and the zone label above it; a later keyword is only used when no area matching an earlier one can be bought. Put a space after the comma or use `;` between prices, because `3880,980` is read as one number. When a keyword matches several areas, the one with the most seats left is picked: areas that show no remaining count rank first, then the highest count, and **Area select order** only breaks ties. With an empty keyword **Area select order** alone decides. FamiTicket reads the same `area_keyword` as one literal string, so a comma-separated list matches nothing there. On ticket quantity pages (`/ticket/ticket/...`), if the selected area has no tickets left (only `0` option, disabled/missing `<select>` with sold-out notice, or a sold-out alert), the bot automatically skips CAPTCHA assist and returns to the area page (preferring an in-page `/ticket/area/` or back link, or `driver.back()` with a refresh). An area that turned out to be sold out this way is skipped for 30 seconds so the next matching area is tried instead; once every matching area has been skipped, they are all tried again.
- **KKTIX**: supports automatic navigation from event pages (`/events/...`) to `/registrations/new` using a blocking `driver.get` (so the asynchronously-rendered ticket list is detected reliably), comma-separated priority keywords in `kktix.area_keyword` (case-insensitive and thousands-comma insensitive, e.g. `VIP, $3,800, $2800`), exclude keywords in `kktix.area_exclude_keyword` (e.g. `身障, 輪椅`), hidden-row/hidden-button filtering, `+` button fallback, automatic refresh when tickets are not yet available or filtered out, pausing auto-refresh when `/registrations/new` prompts for login, Next Step duplicate-click cooldown, and auto-pressing **"電腦配位"** (computer seat assignment) over **"自行選位"** (manual seat map) for seated events.
- **KKTIX step 2 (fill registration info, `/registrations/<order_id>`)**: the bot auto-checks the agreement controls — the "我同意KKTIX系統所分配之門票，購買後將不能更改或退款" radio and the "我已經閱讀並同意 服務條款 與 隱私權政策" checkbox (`person_agree_terms`, matched by label text) — and, when `kktix.auto_press_next_step_button` is enabled, auto-presses the **"確認表單資料"** (confirm form data) button after any CAPTCHA has been filled. It pauses with one-time input focus while a human verification / CAPTCHA is still empty.
- **KHAM (寬宏售票, `https://kham.com.tw/`)**: automates the utiki-platform buy flow — auto-clicks **"我要購票"/"立即購票"** (`#GO_BUY2` / `#GO_BUY`) on the product detail page (`UTK0201_.aspx?PRODUCT_ID=...`), auto-selects a **場次** (session) on `UTK0201_00.aspx` and clicks **"立即訂購"** (auto-refreshing if no sessions are available yet), auto-selects a **票區** (price area) on `UTK0204_.aspx` / `UTK0201_000.aspx` by skipping sold-out rows (case-insensitive `Soldout`/`disabled` classes, sold-out/zero-seat texts, or remaining counts smaller than `ticket_number`) and auto-refreshing when no matching area has seats, and on the seat page (`UTK0205_.aspx`) auto-selects the matching **票別** (ticket type). If an entered seat page (`UTK0205_.aspx`) or computer-seat page (`UTK0201_001.aspx`) turns out to have no available seats/tickets left (or pops a sold-out alert/dialog), the bot automatically dismisses the sold-out notice and returns to the previous page (preferring an in-page "重新選擇票區"/"回上一頁" control, or `driver.back()` with a refresh). With `kham.auto_select_seat` (default `true`), the bot also auto-picks up to `ticket_number` available seats (`#TBL td.empty:not(.selected)`), honoring the already-selected count in `#SELECT_COUNT`. It parses each seat's **排** (row) and **號** (seat number) from its `title` (e.g. `平面座位區-10排-12號`) and prefers **consecutive seats (連號) in the same row** so the selected seats sit right next to each other; when no row has enough consecutive seats, it falls back to same-row packing and finally to the fewest rows, most populated first. For events whose 票區 page is `UTK0201_000.aspx` (with a **自行選位 / 電腦配位** choice), the bot picks **電腦配位** by default (`kham.auto_press_computer_seat`, default `true`) and, on the `UTK0201_001.aspx` result page, fills the ticket quantity (`#AMOUNT`) with `ticket_number`. With `kham.auto_press_add_cart` (default `true`), once seats/quantity, the login CAPTCHA (`#CHK`) and (when shown) account/password are all filled, the bot auto-presses **"加入購物車"** (`#addcart`) to advance to the cart page; this is not payment, and checkout/payment remain manual. While an event is not on sale yet, the bot dismisses the **"尚未啟售"** alert and keeps retrying. When `tixcraft.captcha_assist` / `tixcraft.captcha_auto_ocr` are enabled, the login CAPTCHA (`#CHK`) on `UTK0205_.aspx` / `UTK0201_001.aspx` is also recognized and auto-filled using the same CAPTCHA assist flow. Login remains manual. KHAM reuses the **Date Auto Select** / **Area Auto Select** / CAPTCHA widgets in the GUI under the `kham` section of `settings.json`.
- **Pause / Resume**: click the **Pause / Resume** button in `settings.py` at any time to temporarily pause all automated clicks/refreshes for manual browser control; the bot also automatically pauses when a Cloudflare verification page is detected.
- Account login and payment remain manual in the browser window; the final payment is never submitted by the bot.
- When `tixcraft.captcha_assist` is enabled, the app enlarges and shows the CAPTCHA image in a small Tk window. The user still reads and types the code, and the app only copies that code into `#TicketForm_verifyCode`; it never submits the order form.
- When `tixcraft.captcha_auto_ocr` is enabled, the app first tries to recognize the code locally with `ddddocr` (offline, no API key) and fills it automatically; if recognition fails it falls back to the manual prompt when `captcha_assist` is also enabled.
- When `tixcraft.auto_press_confirm_button` is enabled, the app clicks the "確認張數" (confirm quantity) button only while the verification code field actually holds a code, so an empty or failed CAPTCHA is never submitted. The bot keeps watching the field, so a code typed by hand is still submitted; the same code is never submitted twice and automatic submits are capped at 5 per page. If the page comes back reset after a rejected submit, the quantity and agreement are filled again.
- **Tixcraft seat assignment**: when a page offers a seat-assignment choice, `tixcraft.auto_press_computer_seat` (default: `true`) clicks **電腦配位** (system-assigned seats, the faster path). Manual seat maps (**自行選位**) are never automated: the page is reported and left for manual control.
- Pages the bot cannot drive (no area list on an area page, no quantity `<select>` on a ticket page) are reported once and left untouched instead of being refreshed in a loop, because they may be a seat map you are working on by hand.
- An unrecognised browser alert is left open and reported (at most every 30 seconds) instead of being silently ignored, so the bot no longer stalls without saying why.
- While a configured `tixcraft.sale_time` is still in the future the bot waits for it without blocking the main loop, so alerts, Cloudflare checks and window changes are still handled; refreshes follow `tixcraft.sale_wait_refresh` below.
- `tixcraft.sale_time` (default: `""`) is the sale time the bot waits for, for example `"2026/12/26 12:00"`. It is the only source that arms the wait: when it is empty the bot never waits and refreshes at full speed, even when the page itself advertises a sale time. Set it in the settings GUI ("Sale Time") or directly in `settings.json`. The setting applies to every tixcraft page, so clear it when running the bot for another event whose sale starts earlier.
- `tixcraft.sale_wait_refresh` paces the refreshes before a sale: `enable` (default: `true`) and `tiers`, a list of `{ "before_s": <seconds left>, "interval_s": <minimum seconds between refreshes> }`. The tightest tier that still covers the remaining time wins, `interval_s: 0` means the page must not be refreshed, and a sale further away than every tier is not refreshed either. The default tiers are 30s within an hour, 5s within 10 minutes, 1s within a minute and 0.3s within 10 seconds. The wait never sleeps, so alerts, Cloudflare checks and window changes are still handled, and once the sale has started the normal full-speed behaviour applies.
- A page whose title only says 請稍候 is no longer treated as a Cloudflare challenge unless it really carries a Cloudflare marker, so ordinary waiting pages do not pause the bot.
- CAPTCHA assist settings:
  - `captcha_assist`: opt in to the manual prompt (default: `false`).
  - `captcha_auto_ocr`: opt in to local OCR recognition (default: `false`).
  - `auto_press_confirm_button`: opt in to auto-clicking the confirm quantity button (default: `false`).
  - `captcha_prompt_timeout_s`: seconds before each prompt closes (default: `60`).
  - `captcha_max_retries`: maximum capture/recognize/fill attempts (default: `3`).
- The graphical prompt requires Tkinter and Pillow. If Tk is unavailable, the app temporarily saves the image and prompts in the terminal with the same timeout.
- Local OCR requires the `ddddocr` package (install with `pip install ddddocr`).

# implement introduce
https://stackoverflow.max-everyday.com/2018/03/selenium-chrome-webdriver/

# suggestion 
please run this source code with high performance hardware computer and high speed + stable network.

門票的「限量」是很殘酷的，建議不要用破舊的電腦或連線不穩的手機網路來搶票，因為只要比別人慢個 0.1 秒，票可能就沒了。為了要搶到限量的票真心建議去一下網咖或找一個網路連線穩定且快的地方並使用硬體不差的電腦來搶票。
