"""Configuration loading and normalization for settings.json."""

import json
import os

from bot_modules.common import (
    CONST_APP_VERSION,
    CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS,
    CONST_SELECT_OPTIONS_ARRAY,
    CONST_SELECT_ORDER_DEFAULT,
)


def _normalize_mode(value):
    mode = str(value if value is not None else CONST_SELECT_ORDER_DEFAULT).strip()
    if mode not in CONST_SELECT_OPTIONS_ARRAY:
        return CONST_SELECT_ORDER_DEFAULT
    return mode


def _parse_select_block(cfg, keyword_key):
    enable = bool(cfg.get("enable", True))
    mode = _normalize_mode(cfg.get("mode", CONST_SELECT_ORDER_DEFAULT))
    keyword = ""
    if keyword_key in cfg and cfg[keyword_key] is not None:
        keyword = str(cfg[keyword_key]).strip()
    return enable, mode, keyword


def _parse_sale_wait_tiers(cfg):
    """Normalize tixcraft.sale_wait_refresh.tiers, falling back to the defaults."""
    tiers = []
    raw = cfg.get("tiers") if isinstance(cfg, dict) else None
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                before_s = float(item["before_s"])
                interval_s = max(float(item["interval_s"]), 0.0)
            except (KeyError, TypeError, ValueError):
                continue
            tiers.append({"before_s": before_s, "interval_s": interval_s})
    if not tiers:
        return [dict(tier) for tier in CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS]
    return tiers


def _parse_positive_int(value, default):
    try:
        return max(int(value), 1)
    except (TypeError, ValueError):
        return default


def parse_config(filepath, app_root, current_values):
    """Load and normalize settings.json, returning (config_dict, updated_values)."""
    resolved_path = filepath if filepath is not None else os.path.join(app_root, 'settings.json')

    config_dict = None
    if os.path.isfile(resolved_path):
        with open(resolved_path, encoding='utf-8') as json_data:
            config_dict = json.load(json_data)

    if config_dict is None:
        print("Config error! settings.json not found:", resolved_path)
        return None, {"config_filepath": resolved_path, "config_dict": None}

    values = dict(current_values)
    values["config_filepath"] = resolved_path
    values["config_dict"] = config_dict

    if 'homepage' in config_dict:
        values["homepage"] = config_dict["homepage"]
    if 'browser' in config_dict:
        values["browser"] = str(config_dict["browser"]).strip().lower()

    values["browser_debug_address"] = (
        str(config_dict["browser_debug_address"] or "").strip()
        if 'browser_debug_address' in config_dict
        else ""
    )
    values["ticket_number"] = (
        str(config_dict["ticket_number"]).strip()
        if 'ticket_number' in config_dict
        else ""
    )
    values["facebook_account"] = (
        str(config_dict["facebook_account"])
        if 'facebook_account' in config_dict
        else ""
    )

    # for ["kktix"]
    values["kktix_answer_dictionary"] = ""
    values["kktix_answer_dictionary_list"] = None
    values["kktix_area_keyword"] = ""
    values["kktix_area_exclude_keyword"] = ""
    values["kktix_area_auto_select_mode"] = CONST_SELECT_ORDER_DEFAULT
    if 'kktix' in config_dict:
        kktix_cfg = config_dict["kktix"]
        values["auto_press_next_step_button"] = bool(kktix_cfg.get("auto_press_next_step_button", False))
        values["auto_fill_ticket_number"] = bool(kktix_cfg.get("auto_fill_ticket_number", True))

        if 'area_mode' in kktix_cfg and kktix_cfg["area_mode"] is not None:
            values["kktix_area_auto_select_mode"] = _normalize_mode(kktix_cfg["area_mode"])

        if 'area_keyword' in kktix_cfg:
            values["kktix_area_keyword"] = str(kktix_cfg["area_keyword"] or "").strip()
        if 'area_exclude_keyword' in kktix_cfg:
            values["kktix_area_exclude_keyword"] = str(kktix_cfg["area_exclude_keyword"] or "").strip()
        if 'answer_dictionary' in kktix_cfg:
            ans = str(kktix_cfg["answer_dictionary"] or "").strip()
            values["kktix_answer_dictionary"] = ans
            if ans:
                values["kktix_answer_dictionary_list"] = [x.strip() for x in ans.split(',') if x.strip()]

    # for ["tixcraft"]
    values["date_keyword"] = ""
    values["area_keyword"] = ""
    values["captcha_assist_enabled"] = False
    values["captcha_auto_ocr_enabled"] = False
    values["captcha_prompt_timeout_s"] = 60
    values["captcha_max_retries"] = 3
    values["auto_press_confirm_button_enabled"] = False
    values["tixcraft_auto_press_computer_seat"] = True
    values["tixcraft_sale_time"] = ""
    values["tixcraft_sale_wait_refresh_enabled"] = True
    values["tixcraft_sale_wait_refresh_tiers"] = [
        dict(tier) for tier in CONST_SALE_WAIT_REFRESH_DEFAULT_TIERS
    ]
    if 'tixcraft' in config_dict:
        tc_cfg = config_dict["tixcraft"]
        (
            values["date_auto_select_enable"],
            values["date_auto_select_mode"],
            values["date_keyword"],
        ) = _parse_select_block(tc_cfg.get("date_auto_select", {}), "date_keyword")
        (
            values["area_auto_select_enable"],
            values["area_auto_select_mode"],
            values["area_keyword"],
        ) = _parse_select_block(tc_cfg.get("area_auto_select", {}), "area_keyword")

        values["captcha_assist_enabled"] = bool(tc_cfg.get("captcha_assist", False))
        values["captcha_auto_ocr_enabled"] = bool(tc_cfg.get("captcha_auto_ocr", False))
        values["auto_press_confirm_button_enabled"] = bool(tc_cfg.get("auto_press_confirm_button", False))
        values["tixcraft_auto_press_computer_seat"] = bool(tc_cfg.get("auto_press_computer_seat", True))
        values["captcha_prompt_timeout_s"] = _parse_positive_int(tc_cfg.get("captcha_prompt_timeout_s", 60), 60)
        values["captcha_max_retries"] = _parse_positive_int(tc_cfg.get("captcha_max_retries", 3), 3)
        values["tixcraft_sale_time"] = str(tc_cfg.get("sale_time", "") or "").strip()
        wait_cfg = tc_cfg.get("sale_wait_refresh", {})
        if not isinstance(wait_cfg, dict):
            wait_cfg = {}
        values["tixcraft_sale_wait_refresh_enabled"] = bool(wait_cfg.get("enable", True))
        values["tixcraft_sale_wait_refresh_tiers"] = _parse_sale_wait_tiers(wait_cfg)

    # for ["kham"] (寬宏售票)
    values["kham_date_keyword"] = ""
    values["kham_area_keyword"] = ""
    if 'kham' in config_dict:
        kham_cfg = config_dict["kham"]
        (
            values["kham_date_auto_select_enable"],
            values["kham_date_auto_select_mode"],
            values["kham_date_keyword"],
        ) = _parse_select_block(kham_cfg.get("date_auto_select", {}), "date_keyword")
        (
            values["kham_area_auto_select_enable"],
            values["kham_area_auto_select_mode"],
            values["kham_area_keyword"],
        ) = _parse_select_block(kham_cfg.get("area_auto_select", {}), "area_keyword")

        values["kham_auto_select_seat"] = bool(kham_cfg.get("auto_select_seat", True))
        values["kham_auto_press_add_cart"] = bool(kham_cfg.get("auto_press_add_cart", True))
        values["kham_auto_press_computer_seat"] = bool(kham_cfg.get("auto_press_computer_seat", True))

    hp = values.get("homepage")
    if hp is None or len(str(hp).strip()) == 0:
        values["homepage"] = "https://tixcraft.com/activity/"
    else:
        values["homepage"] = str(hp).strip()

    print_config_summary(values)
    return config_dict, values


def print_config_summary(values):
    print("version", CONST_APP_VERSION)
    print("homepage", values["homepage"])
    print("browser", values["browser"])
    print("browser_debug_address", values["browser_debug_address"])
    print("ticket_number", values["ticket_number"])
    print("facebook_account", values["facebook_account"])

    print("==[kktix]==")
    print("auto_press_next_step_button", values["auto_press_next_step_button"])
    print("auto_fill_ticket_number", values["auto_fill_ticket_number"])
    print("kktix_area_keyword", values["kktix_area_keyword"])
    print("kktix_area_exclude_keyword", values["kktix_area_exclude_keyword"])
    print("kktix_answer_dictionary", values["kktix_answer_dictionary"])

    print("==[tixcraft]==")
    print("date_auto_select_enable", values["date_auto_select_enable"])
    print("date_auto_select_mode", values["date_auto_select_mode"])
    print("date_keyword", values["date_keyword"])
    print("area_auto_select_enable", values["area_auto_select_enable"])
    print("area_auto_select_mode", values["area_auto_select_mode"])
    print("area_keyword", values["area_keyword"])
    print("tixcraft_sale_time", values["tixcraft_sale_time"])
    print("tixcraft_sale_wait_refresh_enabled", values["tixcraft_sale_wait_refresh_enabled"])
    print("tixcraft_sale_wait_refresh_tiers", values["tixcraft_sale_wait_refresh_tiers"])

    print("==[kham]==")
    print("kham_date_auto_select_enable", values["kham_date_auto_select_enable"])
    print("kham_date_auto_select_mode", values["kham_date_auto_select_mode"])
    print("kham_date_keyword", values["kham_date_keyword"])
    print("kham_area_auto_select_enable", values["kham_area_auto_select_enable"])
    print("kham_area_auto_select_mode", values["kham_area_auto_select_mode"])
    print("kham_area_keyword", values["kham_area_keyword"])
    print("kham_auto_select_seat", values["kham_auto_select_seat"])
    print("kham_auto_press_add_cart", values["kham_auto_press_add_cart"])
    print("kham_auto_press_computer_seat", values["kham_auto_press_computer_seat"])
