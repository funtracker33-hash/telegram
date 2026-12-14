# -*- coding: utf-8 -*-
"""خط لوله‌ی فیلتر: برند → بدنه → قیمت → نمونه‌ی بازار → مدل → کارکرد → میانه."""

import re
import time

from .details import debug_dump, extract_details
from .divar import DIVAR_POST_URL
from .pricing import fair_verdict
from .utils import http_json, log, squash, to_int


def scan_and_match(cfg, state, ads):
    """فیلتر + امتیازدهی؛ خروجی: (آگهی‌های واجد شرایط، آمار)."""
    stats = {"fetched": len(ads), "new": 0, "checked": 0, "matched": 0,
             "rej_brand": 0, "rej_body": 0, "rej_price": 0, "rej_year": 0, "rej_km": 0, "rej_fair": 0}
    matches = []
    candidates = []
    max_enrich = int(cfg.get("max_enrich_per_run", 25))
    checked = 0

    for ad in ads:
        if ad["token"] in state["seen"]:
            continue
        if checked >= max_enrich:
            continue
        checked += 1
        state["seen"][ad["token"]] = int(time.time())
        stats["new"] += 1
        stats["checked"] += 1

        try:
            raw = http_json(DIVAR_POST_URL.format(token=ad["token"]))
        except Exception as e:
            log("خطا در جزئیات %s : %s" % (ad["token"], e))
            continue
        det = extract_details(raw)
        if stats["checked"] == 1:
            debug_dump(raw)

        # فیلتر برند/مدل: فقط مدل‌های مجاز؛ لیست خالی/حذف‌شده = بدون محدودیت
        allowed_brands = cfg.get("allowed_brands") or []
        if allowed_brands:
            model_all = squash(det["brand_model"] + " " + ad["title"])
            if not any(squash(b) in model_all for b in allowed_brands):
                stats["rej_brand"] += 1
                log("رد[برند=%s] %s | %s" % (det["brand_model"] or "?", ad["token"], ad["title"]))
                continue

        # فیلتر بدنه: فقط «بی خط و خش»؛ لیست خالی/حذف‌شده = بدون محدودیت
        # اگر ردیف بدنه در آگهی نباشد، از متن توضیحات نتیجه گرفته می‌شود؛ نامشخص = رد
        allowed_bodies = [squash(b) for b in (cfg.get("allowed_body_values") or [])]
        if allowed_bodies:
            body_sq = squash(det["body"])
            if not body_sq:
                # ردیف بدنه وجود ندارد → جستجوی کلیدواژه در توضیحات
                desc_sq = squash(det.get("desc"))
                # ابتدا عبارت‌های سلامت حذف می‌شوند تا «بدون خط و خش» با کلیدواژه‌ی «خط و خش» اشتباه نشود
                d2 = desc_sq
                for phrase in ("بدونرنگشدگی", "بدونخطوخش", "بیخطوخش", "بدونرنگ", "بدنهسالم", "بیرنگ"):
                    d2 = d2.replace(phrase, "")
                intact = any(k in desc_sq for k in ("بدونرنگ", "بدنهسالم", "بیخطوخش", "بدونخطوخش", "بیرنگ"))
                damaged = any(k in d2 for k in ("رنگشدگی", "خطوخش", "صافکاری", "تصادف", "رنگی", "لک"))
                body_ok = intact and not damaged
            else:
                # تطبیق دوسویه تا هم «بدنه سالم» کوتاه‌تر و هم عبارت کامل پوشش داده شود
                body_ok = any(b in body_sq or body_sq in b for b in allowed_bodies)
            if not body_ok:
                stats["rej_body"] += 1
                log("رد[بدنه=%s] %s | %s" % (det["body"] or "نامشخص", ad["token"], ad["title"]))
                continue

        price = det["price"] or to_int(ad.get("list_price_text"))
        if not price or price < int(cfg["price_min_toman"]):
            stats["rej_price"] += 1
            log("رد[قیمت=%s] %s | %s" % (price, ad["token"], ad["title"]))
            continue

        # نمونه‌ی بازار: هر آگهیِ قیمت‌دار به میانگین مدل کمک می‌کند (حتی اگر فیلترهای بعدی را رد کند)
        # کلید فقط دو واژه‌ی اول مدل است تا نمونه‌های هم‌مدل واقعاً جمع شوند (مثلاً «کیا سراتو»)
        model_txt = det["brand_model"] or ad["title"]
        words = re.findall(r"\w+", str(model_txt))
        key = squash("".join(words[:2]) or model_txt)
        cap = int(cfg.get("market_max_samples", 40))
        samples = state["market"].setdefault(key, [])
        samples.append(price)
        if len(samples) > cap:
            state["market"][key] = samples[-cap:]

        year = to_int(det["year"])
        if year is None:
            # جایگزین: سال داخل عنوان آگهی
            m = re.search(r"مدل\s*([۰-۹0-9]{2,4})", ad["title"])
            year = to_int(m.group(1)) if m else None
            if year and year < 100:
                year += 1400 if year < 30 else 1300
        if year is None or year < int(cfg.get("year_min", 0)):
            stats["rej_year"] += 1
            log("رد[مدل=%s] %s | %s" % (det["year"] or "?", ad["token"], ad["title"]))
            continue

        km = det["km"]
        if km is None:
            km = to_int(ad.get("list_km_text"))
        if km is None or not (int(cfg["mileage_min_km"]) <= km <= int(cfg["mileage_max_km"])):
            stats["rej_km"] += 1
            log("رد[کارکرد=%s] %s | %s" % (km, ad["token"], ad["title"]))
            continue

        stats["matched"] += 1
        candidates.append((ad, det, price, key))

    for ad, det, price, key in candidates:
        samples = state["market"].get(key) or []
        verdict = fair_verdict(price, samples, cfg)
        if not verdict["ok"]:
            stats["rej_fair"] += 1
            log("رد[قیمت‌نسبت‌به‌میانه] %s | قیمت=%s میانه=%s" % (ad["token"], price, verdict.get("median")))
            continue

        ad.update({"price": price, "verdict": verdict, **det})
        matches.append((ad, verdict))
    return matches, stats
