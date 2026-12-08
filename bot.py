#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""دیده‌بان خودروهای دیوار → کانال تلگرام.

هر بار اجرا، تازه‌ترین آگهی‌های «سواری و وانت» دیوار را در کل ایران از
API غیررسمی وب‌سایت دیوار می‌گیرد، فیلترهای سخت (قیمت، کارکرد، وضعیت بدنه)
را اعمال می‌کند و آگهی‌هایی که قیمتشان منصفانه یا پایین‌تر از میانگین
مدل مشابه است را به کانال تلگرام می‌فرستد.

فقط کتابخانهٔ استاندارد پایتون (بدون pip). تنظیمات: config.json
توکن تلگرام از متغیرهای محیطی: TELEGRAM_BOT_TOKEN و TELEGRAM_CHAT_ID
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
STATE_PATH = os.path.join(BASE_DIR, "data", "state.json")

DIVAR_SEARCH_URL = "https://api.divar.ir/v8/postlist/w/search"
DIVAR_POST_URL = "https://api.divar.ir/v8/posts-v2/web/{token}"

HTTP_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://divar.ir",
    "Referer": "https://divar.ir/",
}

FA2EN = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
ZWNJ_RE = re.compile(r"[\u200c\u200f\u200e]")


def log(message):
    print("[%s] %s" % (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), message), flush=True)


def normalize(text):
    """حذف نیم‌فاصله، فاصله و علائم برای مقایسهٔ متن فارسی."""
    if not text:
        return ""
    text = str(text).translate(FA2EN)
    text = ZWNJ_RE.sub("", text)
    return re.sub(r"[\s،٬٫,.:\-()«»]+", "", text).lower()


def digits(text):
    """استخراج عدد از متن فارسی/لاتین؛ خروجی int یا None."""
    if text is None:
        return None
    d = re.sub(r"\D", "", str(text).translate(FA2EN))
    return int(d) if d else None


def http_json(url, payload=None, attempts=3):
    """درخواست GET/POST با تلاش مجدد؛ خروجی dict."""
    headers = dict(HTTP_HEADERS)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last_err = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            err = RuntimeError("HTTP %s از %s : %s" % (e.code, url, body))
            if e.code < 500 and e.code != 429:
                raise err  # خطای دائمی؛ تلاش مجدد بی‌فایده است
            last_err = err
        except (urllib.error.URLError, OSError, ValueError) as e:
            last_err = e
        time.sleep(2 * attempt)
    if last_err:
        raise last_err
    raise RuntimeError("درخواست ناموفق: %s" % url)


# --------------------------- جستجوی دیوار ---------------------------

def number_range(min_v, max_v):
    inner = {}
    if min_v is not None:
        inner["minimum"] = str(min_v)
    if max_v is not None:
        inner["maximum"] = str(max_v)
    inner["value"] = dict(inner)
    return {"number_range": inner}


def build_search_payload(cfg, use_mileage_filter=True):
    data = {
        "category": {"str": {"value": "light"}},
        "sort": {"str": {"value": "sort_date"}},
        "price": number_range(cfg["price_min_toman"], cfg.get("price_max_toman")),
        "body_status": {"repeated_string": {"value": ["intact"]}},
    }
    if use_mileage_filter:
        data["mileage"] = number_range(cfg["mileage_min_km"], cfg["mileage_max_km"])
    return {"search_data": {"form_data": {"data": data}}}


def parse_rows(resp):
    ads = []
    for w in resp.get("list_widgets") or []:
        if w.get("widget_type") != "POST_ROW":
            continue
        d = w.get("data") or {}
        token = d.get("token")
        if not token:
            continue
        web = ((w.get("action") or {}).get("payload") or {}).get("web_info") or {}
        info = ((w.get("action_log") or {}).get("server_side_info") or {}).get("info") or {}
        ads.append({
            "token": token,
            "title": d.get("title") or "",
            "subtitle": d.get("subtitle") or "",
            "price_text": d.get("middle_description_text") or "",
            "city": web.get("city_persian") or "",
            "sort_date": info.get("sort_date") or "",
        })
    return ads


def search_divar(cfg):
    """یک تا چند صفحهٔ نتیجهٔ جستجو؛ خروجی: فهرست آگهی‌های خام."""
    ads = []
    last_post_date = None
    server_mileage = True
    max_pages = int(cfg.get("max_pages", 2))
    for page in range(1, max_pages + 1):
        payload = build_search_payload(cfg, server_mileage)
        if last_post_date:
            payload["pagination_data"] = {
                "@type": "type.googleapis.com/post_list.PaginationData",
                "last_post_date": last_post_date,
                "page": page,
                "layer_page": page,
            }
        try:
            resp = http_json(DIVAR_SEARCH_URL, payload)
        except Exception as e:
            if server_mileage:
                # اگر فیلتر کارکرد در سمت سرور پذیرفته نشود، بدون آن ادامه می‌دهیم
                # و کارکرد را در سمت کلاینت (از جزئیات آگهی) چک می‌کنیم.
                log("جستجو با فیلتر کارکرد ناموفق بود (%s)؛ تلاش بدون آن" % e)
                server_mileage = False
                payload = build_search_payload(cfg, False)
                if last_post_date:
                    payload["pagination_data"] = {
                        "@type": "type.googleapis.com/post_list.PaginationData",
                        "last_post_date": last_post_date,
                        "page": page,
                        "layer_page": page,
                    }
                resp = http_json(DIVAR_SEARCH_URL, payload)
            else:
                raise
        ads.extend(parse_rows(resp))
        last_post_date = ((resp.get("pagination") or {}).get("data") or {}).get("last_post_date")
        if not last_post_date:
            break
        time.sleep(2)
    return ads


# --------------------------- جزئیات آگهی ---------------------------

def widget_value(v):
    if isinstance(v, dict):
        return v.get("text") or v.get("title") or v.get("value") or ""
    return v or ""


def extract_details(raw):
    """برند/مدل، سال، کارکرد، وضعیت بدنه، قیمت و تصویر از صفحهٔ جزئیات آگهی."""
    out = {"brand_model": "", "year": "", "mileage_km": None, "body": "", "price": None, "image": ""}
    if not raw:
        return out
    schema = (raw.get("seo") or {}).get("post_seo_schema") or {}
    out["image"] = schema.get("image") or ""
    offer_price = (schema.get("offers") or {}).get("price")
    if offer_price:
        out["price"] = digits(offer_price)
    odo = (schema.get("mileageFromOdometer") or {}).get("value")
    if odo:
        out["mileage_km"] = digits(odo)

    for section in raw.get("sections") or []:
        for w in section.get("widgets") or []:
            wt = w.get("widget_type")
            d = w.get("data") or {}
            pairs = []
            if wt == "GROUP_INFO_ROW":
                for item in d.get("items") or []:
                    pairs.append((item.get("title") or "", widget_value(item.get("value"))))
            elif wt == "UNEXPANDABLE_ROW":
                pairs.append((d.get("title") or "", widget_value(d.get("value"))))
            for title, value in pairs:
                t = str(title)
                v = str(value)
                if "برند و مدل" in t:
                    out["brand_model"] = v
                elif "سال تولید" in t:
                    out["year"] = v.split(" - ")[0].strip()
                elif "کارکرد" in t:
                    out["mileage_km"] = digits(v)
                elif t.strip() == "بدنه":
                    out["body"] = v
    return out


def body_is_intact(body_text, cfg):
    """فقط بدنهٔ کاملاً سالم و بدون رنگ."""
    n = normalize(body_text)
    if not n:
        return False
    for allowed in cfg.get("allowed_body_values") or ["بدنه سالم، رنگ‌شدگی ندارد"]:
        if normalize(allowed) == n:
            return True
    # پشتیبان: «سالم» باشد و نشانی از رنگ/تصادف/صافکاری نداشته باشد
    return ("سالم" in n) and not any(k in n for k in ("رنگ", "تصادف", "صافکاری"))


# --------------------------- قیمت منصفانه ---------------------------

def median(values):
    vs = sorted(values)
    n = len(vs)
    if n == 0:
        return None
    mid = n // 2
    if n % 2:
        return vs[mid]
    return (vs[mid - 1] + vs[mid]) / 2.0


def fair_verdict(price, samples, cfg):
    """آیا قیمت منصفانه یا پایین‌تر از میانگین (میانهٔ) مدل مشابه است؟"""
    n = len(samples)
    max_ratio = float(cfg.get("fair_max_ratio", 0.95))
    if n < int(cfg.get("fair_min_samples", 8)):
        return {"ok": False, "samples": n, "median": None, "ratio": None, "reason": "sample_low"}
    med = median(samples)
    ratio = (price / float(med)) if med else None
    ok = ratio is not None and ratio <= max_ratio
    return {"ok": ok, "samples": n, "median": med, "ratio": ratio,
            "reason": "" if ok else "above_fair"}


# --------------------------- حافظه (state) ---------------------------

def load_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    if not isinstance(data.get("seen"), dict):
        data["seen"] = {}
    if not isinstance(data.get("market"), dict):
        data["market"] = {}
    return data


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def prune_state(state, cfg):
    now = int(time.time())
    ttl = int(cfg.get("seen_ttl_days", 30)) * 86400
    state["seen"] = {t: ts for t, ts in state["seen"].items() if now - int(ts or 0) < ttl}
    cap = int(cfg.get("market_max_samples", 40))
    for key in list(state["market"].keys()):
        vals = state["market"][key]
        if isinstance(vals, list) and len(vals) > cap:
            state["market"][key] = vals[-cap:]


# --------------------------- تلگرام ---------------------------

def escape_html(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_price(p):
    if not p:
        return "توافقی"
    return "{:,}".format(int(p)).replace(",", "٬")


def format_km(km):
    if not km:
        return "نامشخص"
    return "%s کیلومتر" % ("{:,}".format(int(km)).replace(",", "٬"))


def build_message(ad, det, verdict):
    lines = [
        "🚗 <b>%s</b>" % escape_html(ad.get("title") or ""),
        "💵 قیمت: <b>%s تومان</b>" % format_price(ad.get("price")),
        "🚙 %s | مدل %s" % (
            escape_html(det.get("brand_model") or ad.get("subtitle") or "نامشخص"),
            escape_html(det.get("year") or "نامشخص"),
        ),
        "🛣 کارکرد: %s" % format_km(det.get("mileage_km")),
        "📍 %s" % escape_html(ad.get("city") or ""),
    ]
    if verdict.get("median"):
        lines.append("📊 میانگین مدل مشابه: %s تومان (%s نمونه)" % (
            format_price(verdict["median"]), verdict["samples"]))
    lines.append("")
    lines.append("🔗 https://divar.ir/v/%s" % ad["token"])
    return "\n".join(lines)


def tg_send(cfg, ad, det, verdict):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        log("TELEGRAM_BOT_TOKEN یا TELEGRAM_CHAT_ID تنظیم نشده؛ ارسال نشد (dry-run)")
        return False
    text = build_message(ad, det, verdict)
    photo = det.get("image") or ""
    if photo:
        try:
            http_json("https://api.telegram.org/bot%s/sendPhoto" % token, {
                "chat_id": chat,
                "photo": photo,
                "caption": text,
                "parse_mode": "HTML",
            })
            return True
        except Exception as e:
            log("sendPhoto ناموفق (%s)؛ ارسال متن ساده" % e)
    try:
        http_json("https://api.telegram.org/bot%s/sendMessage" % token, {
            "chat_id": chat,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        })
        return True
    except Exception as e:
        log("sendMessage ناموفق: %s" % e)
        return False


# --------------------------- اجرای اصلی ---------------------------

def main():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    state = load_state()
    first_run = len(state["seen"]) == 0
    seed_only = first_run and bool(cfg.get("first_run_seed_only", True))

    ads = search_divar(cfg)
    log("آگهی دریافتی از جستجو: %d" % len(ads))

    candidates = []
    for ad in ads:
        is_new = ad["token"] not in state["seen"]
        state["seen"][ad["token"]] = int(time.time())
        if is_new:
            candidates.append(ad)
    log("آگهی جدید: %d" % len(candidates))

    if seed_only:
        log("اجرای اول: آگهی‌ها فقط ثبت شدند و چیزی به کانال ارسال نشد "
            "(برای غیرفعال کردن: first_run_seed_only=false در config.json)")

    matched = 0
    posted = 0
    enriched = 0
    max_enrich = int(cfg.get("max_enrich_per_run", 25))
    for ad in candidates:
        if enriched >= max_enrich:
            log("سقف دریافت جزئیات در این اجرا پر شد؛ بقیه در اجرای بعدی بررسی می‌شوند")
            break
        enriched += 1
        try:
            raw = http_json(DIVAR_POST_URL.format(token=ad["token"]))
        except Exception as e:
            log("خطا در گرفتن جزئیات %s : %s" % (ad["token"], e))
            continue
        det = extract_details(raw)
        price = det["price"] or digits(ad.get("price_text"))
        ad["price"] = price
        if not price:
            continue  # آگهی توافقی/بدون قیمت
        if price < int(cfg["price_min_toman"]):
            continue
        km = det["mileage_km"]
        if km is None:
            continue
        if km < int(cfg["mileage_min_km"]) or km > int(cfg["mileage_max_km"]):
            continue
        if not body_is_intact(det.get("body"), cfg):
            continue

        model_key = normalize(det["brand_model"] or ad["title"]) or "unknown"
        year_key = normalize(det["year"]) or "unknown"
        key = model_key + "|" + year_key
        samples = state["market"].setdefault(key, [])
        samples.append(price)
        cap = int(cfg.get("market_max_samples", 40))
        if len(samples) > cap:
            state["market"][key] = samples[-cap:]
            samples = state["market"][key]

        verdict = fair_verdict(price, samples, cfg)
        ad.update(det)
        ad["verdict"] = verdict
        matched += 1
        if verdict["ok"]:
            log("واجد شرایط: %s | قیمت %s | میانه %s | کارکرد %s" % (
                ad["token"], price, verdict["median"], km))

    if not seed_only:
        for ad in [a for a in candidates if "verdict" in a]:
            if posted >= int(cfg.get("max_posts_per_run", 10)):
                break
            if not ad["verdict"]["ok"]:
                continue
            if tg_send(cfg, ad, ad, ad["verdict"]):
                posted += 1
            time.sleep(1)

    prune_state(state, cfg)
    save_state(state)
    log("خلاصه: جدید=%d، واجد شرایط سخت=%d، ارسال به کانال=%d" % (len(candidates), matched, posted))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("خطای کلی: %r" % e)
        raise
