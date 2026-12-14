# -*- coding: utf-8 -*-
"""اجرای یک دور کامل: جستجو → فیلتر → ارسال → ذخیره‌ی state."""

import json
import time

from .divar import search_divar
from .scanner import scan_and_match
from .state import load_state, prune_state, save_state
from .telegram_client import send_ad, send_test
from .utils import log


def run_once(cfg):
    state = load_state()
    if cfg.get("send_test_message"):
        send_test()
    ads = search_divar(cfg)
    log("آگهی دریافت‌شده: %d" % len(ads))

    matches, stats = scan_and_match(cfg, state, ads)
    log("خلاصه‌ی فیلتر: %s" % json.dumps(stats, ensure_ascii=False))

    posted = 0
    limit = int(cfg.get("max_posts_per_run", 10))
    for ad, verdict in matches:
        if posted >= limit:
            break
        log("ارسال: %s | قیمت %s | میانه %s" % (ad["token"], ad["price"], verdict["median"]))
        send_ad(ad, {k: v for k, v in ad.items() if k in ("brand_model", "year", "km", "body", "price", "image", "city")}, verdict)
        posted += 1
        time.sleep(1)

    prune_state(state, cfg)
    save_state(state)
    log("ارسال به کانال: %d" % posted)
    return posted
