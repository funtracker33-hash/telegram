# -*- coding: utf-8 -*-
"""جستجوی دیوار: ساخت payload، چندصفحه‌سازی و استخراج ردیف‌های لیست."""

import json
import time
from collections import Counter

from .utils import http_json, log

DIVAR_SEARCH_URL = "https://api.divar.ir/v8/postlist/w/search"
DIVAR_POST_URL = "https://api.divar.ir/v8/posts-v2/web/{token}"


def number_range(min_v, max_v):
    inner = {"value": {}}
    if min_v is not None:
        inner["minimum"] = str(min_v)
    if max_v is not None:
        inner["maximum"] = str(max_v)
    inner["value"] = {k: v for k, v in inner.items() if k != "value"}
    return {"number_range": inner}


def build_search_payload(cfg):
    payload = {
        "search_data": {
            "form_data": {
                "data": {
                    "category": {"str": {"value": "light"}},
                    "sort": {"str": {"value": "sort_date"}},
                    "price": number_range(cfg["price_min_toman"], cfg.get("price_max_toman")),
                    "mileage": number_range(cfg["mileage_min_km"], cfg["mileage_max_km"]),
                }
            }
        }
    }
    # فیلتر شهر: لیست city_ids در config.json؛ حذف کلید یا لیست خالی = کل ایران.
    city_ids = cfg.get("city_ids") or []
    if city_ids:
        payload["city_ids"] = [str(c) for c in city_ids]
    return payload


def list_widgets(resp):
    """ویجت‌های لیست؛ سازگار با ساختارهای مختلف پاسخ دیوار."""
    data = resp.get("data") or {}
    for cand in (
        data.get("list_widgets"),
        resp.get("list_widgets"),
        (data.get("widgets") or {}).get("list_items"),
        data.get("list_items"),
    ):
        if isinstance(cand, list) and cand:
            return cand
    return []


def parse_rows(resp):
    ads = []
    for w in list_widgets(resp):
        if w.get("widget_type") not in ("POST_ROW", "POST_AD", None):
            continue
        d = w.get("data") or {}
        token = d.get("token")
        if not token:
            continue
        payload = (w.get("action") or {}).get("payload") or {}
        web = payload.get("web_info") or {}
        ads.append({
            "token": token,
            "title": d.get("title") or "",
            "subtitle": d.get("subtitle") or "",
            "list_price_text": d.get("middle_description_text") or "",
            "list_km_text": d.get("top_description_text") or "",
            "city": web.get("city_persian") or "",
        })
    return ads


def search_divar(cfg):
    """چند صفحه آخرین آگهی‌ها؛ خروجی: لیست آگهی خام."""
    if cfg.get("city_ids"):
        log("فیلتر شهر فعال: %d شهر/شهرستان" % len(cfg["city_ids"]))
    ads, last_date = [], None
    for page in range(1, int(cfg.get("max_pages", 2)) + 1):
        payload = build_search_payload(cfg)
        if last_date:
            payload["pagination_data"] = {
                "@type": "type.googleapis.com/post_list.PaginationData",
                "last_post_date": last_date,
                "page": page,
                "layer_page": page,
            }
        resp = http_json(DIVAR_SEARCH_URL, payload)
        rows = parse_rows(resp)
        if page == 1 and not rows:
            log("هشدار: هیچ آگهی استخراج نشد؛ کلیدهای پاسخ: %s | data: %s"
                % (list(resp.keys()), list((resp.get("data") or {}).keys())))
        ads.extend(rows)
        pagination = resp.get("pagination") or (resp.get("data") or {}).get("pagination") or {}
        last_date = (pagination.get("data") or {}).get("last_post_date")
        if not last_date:
            break
        time.sleep(2)
    city_counts = Counter((a.get("city") or "نامشخص") for a in ads)
    log("شهرها: %s" % json.dumps(city_counts.most_common(15), ensure_ascii=False))
    return ads
