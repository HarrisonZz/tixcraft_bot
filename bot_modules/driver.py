"""WebDriver lifecycle, pause file control, Cloudflare detection, and modal checks."""

import os
import platform

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.service import Service as FirefoxService

from bot_modules.runtime import get_context


def create_driver(browser_name=None, headless=False, debug_address=None):
    ctx = get_context()
    target_browser = (browser_name or ctx.browser or "chrome").strip().lower()
    root_dir = ctx.get_app_root()
    is_windows = platform.system() == "Windows"

    # 決定是否要「附加」到已開啟的 Chrome（remote debugging）。
    attach_address = ""
    if debug_address is not None:
        attach_address = str(debug_address).strip()
    elif ctx.browser_debug_address:
        attach_address = str(ctx.browser_debug_address).strip()

    if target_browser == "chrome":
        driver_filename = "chromedriver.exe" if is_windows else "chromedriver"
        chromedriver_path = os.path.join(root_dir, "webdriver", driver_filename)

        chrome_options = ctx.webdriver.ChromeOptions()
        chrome_options.page_load_strategy = "eager"
        chrome_options.unhandled_prompt_behavior = "ignore"

        if attach_address:
            # 附加到已手動開啟（並已通過 Cloudflare / 登入）的 Chrome，
            # 不再由程式啟動新的 Chrome。
            # 注意：attach 模式下 chromedriver 不接受 excludeSwitches 等 launch-only
            # 選項（新版 chromedriver 會回 "unrecognized chrome option"），所以這裡
            # 不加 excludeSwitches。
            print("Attaching to existing Chrome via remote debugging: %s" % attach_address)
            chrome_options.add_experimental_option("debuggerAddress", attach_address)
        else:
            chrome_options.add_experimental_option("excludeSwitches", ['enable-automation'])
            if headless:
                chrome_options.add_argument("--headless=new")
                chrome_options.add_argument("--no-sandbox")
                chrome_options.add_argument("--disable-dev-shm-usage")
            else:
                for ext_name in ("AdBlock.crx", "BlockYourselfFromAnalytics.crx"):
                    extension_path = os.path.join(root_dir, "webdriver", ext_name)
                    if os.path.isfile(extension_path):
                        chrome_options.add_extension(extension_path)
                    else:
                        print("extension not exist:", extension_path)

        if os.path.isfile(chromedriver_path):
            service = ChromeService(executable_path=chromedriver_path)
            return ctx.webdriver.Chrome(service=service, options=chrome_options)
        # Fall back to Selenium 4 Selenium Manager when local driver binary is absent.
        return ctx.webdriver.Chrome(options=chrome_options)

    if target_browser == "firefox":
        if attach_address:
            raise ValueError(
                "browser_debug_address is only supported for 'chrome'; "
                "firefox attach is not implemented."
            )

        driver_filename = "geckodriver.exe" if is_windows else "geckodriver"
        geckodriver_path = os.path.join(root_dir, "webdriver", driver_filename)

        firefox_options = ctx.webdriver.FirefoxOptions()
        firefox_options.page_load_strategy = "eager"
        firefox_options.unhandled_prompt_behavior = "ignore"
        if headless:
            firefox_options.add_argument("-headless")

        if os.path.isfile(geckodriver_path):
            service = FirefoxService(executable_path=geckodriver_path)
            return ctx.webdriver.Firefox(service=service, options=firefox_options)
        return ctx.webdriver.Firefox(options=firefox_options)

    raise ValueError("Unsupported browser: %s (expected 'chrome' or 'firefox')" % target_browser)


def get_pause_file_path():
    ctx = get_context()
    return os.path.join(ctx.get_app_root(), '.bot_paused')


def is_bot_paused(pause_file=None):
    path = pause_file if pause_file is not None else get_pause_file_path()
    return os.path.isfile(path)


def set_bot_paused(paused, pause_file=None):
    path = pause_file if pause_file is not None else get_pause_file_path()
    if paused:
        with open(path, 'w', encoding='utf-8') as f:
            f.write('paused\n')
        return True
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
    return False


def toggle_bot_paused(pause_file=None):
    return set_bot_paused(not is_bot_paused(pause_file), pause_file)


CLOUDFLARE_TITLE_MARKERS = (
    'just a moment',
    'attention required! | cloudflare',
    'checking your browser',
)

# A bare 請稍候 title is also used by ordinary waiting / queue pages, so it
# only counts as Cloudflare when the page really carries a Cloudflare marker.
CLOUDFLARE_AMBIGUOUS_TITLE_MARKERS = ('請稍候',)
CLOUDFLARE_HTML_MARKERS = ('cdn-cgi/challenge-platform', 'challenges.cloudflare.com')
CLOUDFLARE_SELECTORS = (
    '#challenge-form',
    '#challenge-running',
    '#cf-challenge-running',
    '.cf-turnstile',
    'iframe[src*="challenges.cloudflare.com"]',
)


def _cloudflare_elements_visible(drv):
    for selector in CLOUDFLARE_SELECTORS:
        try:
            elements = drv.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                if el.is_displayed():
                    return True
        except Exception:
            pass
    return False


def _cloudflare_html_marker_present(drv):
    try:
        html = drv.execute_script(
            "return document.documentElement ? document.documentElement.innerHTML : '';"
        ) or ''
    except Exception:
        return False
    return any(marker in html for marker in CLOUDFLARE_HTML_MARKERS)


def is_cloudflare_challenge_page(url=None):
    ctx = get_context()
    if url and '/cdn-cgi/challenge-platform' in url:
        return True

    if ctx.driver is None:
        return False

    title = ''
    try:
        title = (ctx.driver.title or '').strip().lower()
    except Exception:
        pass

    if any(marker in title for marker in CLOUDFLARE_TITLE_MARKERS):
        return True

    if _cloudflare_elements_visible(ctx.driver):
        return True

    if any(marker in title for marker in CLOUDFLARE_AMBIGUOUS_TITLE_MARKERS):
        return _cloudflare_html_marker_present(ctx.driver)

    return False


def _is_page_dialog_open():
    # Detect modal dialogs that block the page but are NOT native alert().
    # The utiki/KHAM platform shows messages via a jQuery UI dialog
    # (#dialog-message, used by alert1/confirm1) or SweetAlert (.swal2-container,
    # used by sAlert/sAlert2). Those never surface through driver.switch_to.alert,
    # so without this check the main loop would keep clicking through them (e.g.
    # re-selecting seats behind the "請於10分鐘內完成結帳" prompt).
    ctx = get_context()
    if ctx.driver is None:
        return False
    for selector in ("#dialog-message", ".swal2-container", ".swal-overlay"):
        try:
            el = ctx.driver.find_element(By.CSS_SELECTOR, selector)
            if el.is_displayed() and (el.text or "").strip():
                return True
        except Exception:
            continue
    return False
