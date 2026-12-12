#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
دیده‌بان آگهی‌های خودرو دیوار → کانال تلگرام (نسخه بازنویسی‌شده)

هر اجرا آخرین آگهی‌های «سواری» دیوار را می‌گیرد و فقط آگهی‌هایی که
همه‌ی این شرط‌ها را دارند به کانال می‌فرستد:

  1) قیمت ≥ price_min_toman              (پیش‌فرض ۲,۰۰۰,۰۰۰,۰۰۰ تومان)
  2) کارکرد بین mileage_min_km و mileage_max_km   (۲,۰۰۰ تا ۱۰۰,۰۰۰)
  3) مدل ≥ year_min                      (پیش‌فرض ۱۴۰۱ یعنی بالای ۱۴۰۰)
  4) بدنه فقط «بدنه سالم، رنگ‌شدگی ندارد» (بی خط و خش) — از allowed_body_values
  5) قیمت پایین‌تر از میانه‌ی آگهی‌های مشابه (همان مدل، از همه‌ی سال‌ها)

اجرای سراسری: درخواست جستجو فیلد شهر (city_ids) ندارد → نتایج از «کل ایران» است.
چند مخاطب: در TELEGRAM_CHAT_ID چند شناسه را با کاما جدا کن؛ به همه ارسال می‌شود.

اجرا:  python bot.py            (یک‌بار اجرا و خروج — مناسب cron و Actions)
تست:   python bot.py --selftest (بدون شبکه، با داده‌ی ساختگی)

تنظیمات: config.json  |  توکن و chat_id از متغیرهای محیطی:
  TELEGRAM_BOT_TOKEN و TELEGRAM_CHAT_ID
فقط کتابخانه استاندارد پایتون — بدون pip.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
STATE_PATH = os.path.join(BASE_DIR, "data", "state.json")

DIVAR_SEARCH_URL = "https://api.divar.ir/v8/postlist/w/search"
DIVAR_POST_URL = "https://api.divar.ir/v8/posts-v2/web/{token}"
TG_URL = "https://api.telegram.org/bot{token}/{method}"

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://divar.ir",
    "Referer": "https://divar.ir/",
}

FA2EN = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
JUNK_RE = re.compile(r"[\u200c\u200f\u200e\s،٬،.:\u061b;()\-—–]")


def log(msg):
    print("[%s] %s" % (datetime.now(timezone.utc).strftime("%H:%M:%S"), msg), flush=True)


def to_int(text):
    """اولین عدد داخل متن فارسی/لاتین؛ None اگر نباشد."""
    if text is None:
        return None
    d = re.sub(r"\D", "", str(text).translate(FA2EN))
    return int(d) if d else None


def squash(text):
    """متن را برای مقایسه فارسی یکدست می‌کند (اعداد + حذف نیم‌فاصله/فاصله/علائم)."""
    if not text:
        return ""
    return JUNK_RE.sub("", str(text).translate(FA2EN)).lower()


def http_json(url, payload=None, attempts=3):
    data = None
    headers = dict(HEADERS)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last = None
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
                raise err
            last = err
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = e
        time.sleep(2 * attempt)
    raise last or RuntimeError("درخواست ناموفق: %s" % url)


# ---------------------------- جستجوی دیوار ----------------------------

def number_range(min_v, max_v):
    inner = {"value": {}}
    if min_v is not None:
        inner["minimum"] = str(min_v)
    if max_v is not None:
        inner["maximum"] = str(max_v)
    inner["value"] = {k: v for k, v in inner.items() if k != "value"}
    return {"number_range": inner}


def build_search_payload(cfg):
    # بدون هیچ فیلد شهر → جستجو در کل ایران انجام می‌شود.
    return {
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


# ---------------------------- جزئیات آگهی ----------------------------

def widget_value(v):
    if isinstance(v, dict):
        return v.get("text") or v.get("title") or v.get("value") or ""
    return v or ""


def iter_pairs(raw):
    """همه‌ی جفت‌های (عنوان، مقدار) داخل بخش‌های صفحه‌ی آگهی."""
    for container in (raw.get("sections"), (raw.get("data") or {}).get("sections")):
        for section in container or []:
            for w in section.get("widgets") or []:
                wt = w.get("widget_type")
                d = w.get("data") or {}
                if wt == "GROUP_INFO_ROW":
                    for item in d.get("items") or []:
                        yield item.get("title") or "", widget_value(item.get("value"))
                elif wt == "UNEXPANDABLE_ROW":
                    yield d.get("title") or "", widget_value(d.get("value"))


def extract_details(raw):
    """برند/مدل، سال، کارکرد، بدنه، قیمت، شهر و عکس — با چند مسیر جایگزین."""
    out = {"brand_model": "", "year": "", "km": None, "body": "", "price": None, "image": "", "city": "", "desc": ""}
    if not raw:
        return out

    schema = (raw.get("seo") or {}).get("post_seo_schema") or raw.get("post_seo_schema") or {}
    out["image"] = schema.get("image") or ""
    out["price"] = to_int((schema.get("offers") or {}).get("price"))
    odo = (schema.get("mileageFromOdometer") or {}).get("value")
    if odo:
        out["km"] = to_int(odo)

    for title, value in iter_pairs(raw):
        t = squash(title)
        v = str(value)
        if "برندومدل" in t:
            out["brand_model"] = v
        elif "سالتولید" in t or t == "مدل":
            out["year"] = v.split(" - ")[0].strip()
        elif "کارکرد" in t:
            out["km"] = to_int(v)
        elif t == "بدنه":
            out["body"] = v
        elif "قیمت" in t and out["price"] is None:
            out["price"] = to_int(v)
        elif "شهر" in t and not out["city"]:
            out["city"] = v

    # متن توضیحات آگهی (برای آگهی‌هایی که ردیف «بدنه» ندارند)
    for container in (raw.get("sections"), (raw.get("data") or {}).get("sections")):
        for section in container or []:
            for w in section.get("widgets") or []:
                if w.get("widget_type") == "DESCRIPTION_ROW":
                    t = (w.get("data") or {}).get("text")
                    if t:
                        out["desc"] = str(t)
                        break
    return out


# ---------------------------- قیمت منصفانه ----------------------------

def median(values):
    vs = sorted(values)
    n = len(vs)
    mid = n // 2
    return vs[mid] if n % 2 else (vs[mid - 1] + vs[mid]) / 2.0


def fair_verdict(price, samples, cfg):
    """قیمت باید کمتر از میانه‌ی نمونه‌های مشابه باشد."""
    min_samples = int(cfg.get("fair_min_samples", 3))
    if len(samples) < min_samples:
        return {"ok": False, "samples": len(samples), "median": None, "reason": "sample_low"}
    med = median(samples)
    max_ratio = float(cfg.get("fair_max_ratio", 0.98))
    ratio = price / float(med) if med else None
    ok = ratio is not None and ratio < max_ratio
    return {"ok": ok, "samples": len(samples), "median": med, "reason": "" if ok else "above_fair"}


# ---------------------------- حافظه ----------------------------

def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data.setdefault("seen", {})
    data.setdefault("market", {})
    if not isinstance(data["seen"], dict):
        data["seen"] = {}
    if not isinstance(data["market"], dict):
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
    for key in list(state["market"]):
        vals = state["market"][key]
        if isinstance(vals, list) and len(vals) > cap:
            state["market"][key] = vals[-cap:]


# ---------------------------- تلگرام ----------------------------

def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fmt_price(p):
    return "{:,}".format(int(p)).replace(",", "٬") if p else "توافقی"


def fmt_km(km):
    return "%s کیلومتر" % ("{:,}".format(int(km)).replace(",", "٬")) if km else "نامشخص"


def build_message(ad, det, verdict):
    lines = [
        "🚗 <b>%s</b>" % esc(ad.get("title") or ""),
        "💰 قیمت: <b>%s تومان</b>" % fmt_price(det.get("price") or ad.get("price")),
        "🚙 %s | مدل %s" % (
            esc(det.get("brand_model") or ad.get("subtitle") or "نامشخص"),
            esc(det.get("year") or "نامشخص"),
        ),
        "📍 کارکرد: %s" % fmt_km(det.get("km")),
        "🎨 بدنه: %s" % esc(det.get("body") or "نامشخص"),
        "📌 %s" % esc(det.get("city") or ad.get("city") or ""),
    ]
    if verdict.get("median"):
        lines.append("📊 میانه‌ی %s آگهی مشابه: %s تومان" % (
            verdict["samples"], fmt_price(verdict["median"])))
    lines.append("")
    lines.append("🔗 https://divar.ir/v/%s" % ad["token"])
    return "\n".join(lines)


def tg_call(token, method, payload):
    return http_json(TG_URL.format(token=token, method=method), payload)


def tg_chat_ids():
    """همه‌ی chat_idها از متغیر محیطی؛ چند شناسه با کاما جدا می‌شوند."""
    raw = os.environ.get("TELEGRAM_CHAT_ID", "")
    return [c.strip() for c in raw.replace("،", ",").split(",") if c.strip()]


def send_ad(ad, det, verdict):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chats = tg_chat_ids()
    if not token or not chats:
        raise RuntimeError("TELEGRAM_BOT_TOKEN یا TELEGRAM_CHAT_ID تنظیم نشده است")
    text = build_message(ad, det, verdict)
    image = det.get("image") or ""
    sent_any = False
    last_err = None
    for chat in chats:
        try:
            if image:
                try:
                    tg_call(token, "sendPhoto", {
                        "chat_id": chat, "photo": image,
                        "caption": text, "parse_mode": "HTML",
                    })
                    sent_any = True
                    continue
                except Exception as e:
                    log("sendPhoto به chat_id=%s ناموفق (%s)؛ ارسال متنی" % (chat, e))
            tg_call(token, "sendMessage", {
                "chat_id": chat, "text": text,
                "parse_mode": "HTML", "disable_web_page_preview": False,
            })
            sent_any = True
        except Exception as e:
            last_err = e
            log("ارسال به chat_id=%s ناموفق: %s" % (chat, e))
    if not sent_any:
        raise last_err or RuntimeError("هیچ پیامی ارسال نشد")
    return True


# ---------------------------- اجرای اصلی ----------------------------

def send_test():
    """تست توکن و همه‌ی chat_idها؛ نتیجه در لاگ Actions دیده می‌شود."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chats = tg_chat_ids()
    if not token or not chats:
        log("تست: TELEGRAM_BOT_TOKEN یا TELEGRAM_CHAT_ID خالی است!")
        return False
    try:
        me = tg_call(token, "getMe", {})
        username = (me.get("result") or {}).get("username") or "?"
        log("تست توکن: OK — ربات @%s" % username)
    except Exception as e:
        log("تست توکن ناموفق: %s" % e)
        return False
    ok = True
    for chat in chats:
        try:
            tg_call(token, "sendMessage", {
                "chat_id": chat,
                "text": "✅ تست اتصال ربات دیوار — توکن و chat_id درست است.",
            })
            log("تست ارسال: OK — پیام آزمایشی به chat_id=%s رسید." % chat)
        except Exception as e:
            ok = False
            log("تست ارسال ناموفق به chat_id=%s : %s (احتمالاً کاربر هنوز روی Start ربات نزده)" % (chat, e))
    return ok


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


def debug_dump(raw):
    """لاگ ساختار اولین آگهی برای عیب‌یابی؛ با config->debug=false خاموش می‌شود."""
    log("DIAG: کلیدهای پاسخ جزئیات: %s" % list(raw.keys()))
    for title, value in list(iter_pairs(raw))[:20]:
        log("DIAG: %r -> %r" % (title, value))
    schema = (raw.get("seo") or {}).get("post_seo_schema") or {}
    log("DIAG: seo price=%r odo=%r" % (
        (schema.get("offers") or {}).get("price"),
        (schema.get("mileageFromOdometer") or {}).get("value")))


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


def main():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    if "--selftest" in sys.argv:
        return selftest(cfg)
    return run_once(cfg)


def selftest(cfg):
    """تست آفلاین کل خط لوله با داده‌ی ساختگی."""
    def row(token, title, price_text, km_text):
        return {"widget_type": "POST_ROW",
                "data": {"token": token, "title": title,
                         "middle_description_text": price_text,
                         "top_description_text": km_text,
                         "subtitle": ""},
                "action": {"payload": {"web_info": {"city_persian": "تهران"}}}}

    ads = [
        row("t1", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۰۰۰٬۰۰۰٬۰۰۰", "۴۰٬۰۰۰"),
        row("t2", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۳۰۰٬۰۰۰٬۰۰۰", "۳۰٬۰۰۰"),
        row("t3", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۱۰۰٬۰۰۰٬۰۰۰", "۵۰٬۰۰۰"),
        row("t4", "پژو پارس، مدل ۱۴۰۰", "۲٬۴۰۰٬۰۰۰٬۰۰۰", "۸۰٬۰۰۰"),
        row("t5", "پژو پارس، مدل ۱۴۰۲", "۱٬۵۰۰٬۰۰۰", "۲۰٬۰۰۰"),
        row("t6", "سمند EF7، مدل ۱۴۰۲", "۲٬۵۰۰٬۰۰۰٬۰۰۰", "۶۰٬۰۰۰"),
        row("t7", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۰۵۰٬۰۰۰٬۰۰۰", "۴۵٬۰۰۰"),
        row("t8", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۰۰۰٬۰۰۰٬۰۰۰", "۴۵٬۰۰۰"),
        row("t9", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۰۰۰٬۰۰۰٬۰۰۰", "۴۵٬۰۰۰"),
    ]

    def detail(brand, year, km, body, price, desc=""):
        widgets = [{"widget_type": "GROUP_INFO_ROW", "data": {"items": [
            {"title": "برند و مدل", "value": {"text": brand}},
            {"title": "سال تولید", "value": {"text": year}},
            {"title": "کارکرد", "value": {"text": km}},
            {"title": "بدنه", "value": {"text": body}},
        ]}}]
        if desc:
            widgets.append({"widget_type": "DESCRIPTION_ROW", "data": {"text": desc}})
        return {"seo": {"post_seo_schema": {"offers": {"price": price},
                                            "mileageFromOdometer": {"value": km}}},
                "sections": [{"widgets": widgets}]}

    details = {
        "t1": detail("پژو ۲۰۷", "۱۴۰۲", "۴۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۰۰۰۰۰۰۰۰۰"),
        "t2": detail("پژو ۲۰۷", "۱۴۰۲", "۳۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۳۰۰۰۰۰۰۰۰"),
        "t3": detail("پژو ۲۰۷", "۱۴۰۲", "۵۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۱۰۰۰۰۰۰۰۰"),
        "t4": detail("پژو پارس", "۱۴۰۰", "۸۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۴۰۰۰۰۰۰۰۰"),
        "t5": detail("پژو پارس", "۱۴۰۲", "۲۰٬۰۰۰ کیلومتر", "خط و خش جزئی", "۲۹۰۰۰۰۰۰۰۰"),
        "t6": detail("سمند EF7", "۱۴۰۲", "۶۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۵۰۰۰۰۰۰۰۰"),
        "t7": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "خط و خش جزئی", "۲۰۵۰۰۰۰۰۰۰"),
        "t8": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "", "۲۰۰۰۰۰۰۰۰۰", "بدون رنگ و بدون خط و خش، کارکرد واقعی"),
        "t9": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "", "۲۰۰۰۰۰۰۰۰۰", "فروش فوری، معاوضه هم می‌کنم"),
    }

    orig_http = http_json
    orig_post = DIVAR_POST_URL

    def fake_http(url, payload=None, attempts=3):
        if url == DIVAR_SEARCH_URL:
            return {"list_widgets": ads}
        for token, raw in details.items():
            if url.endswith("/" + token):
                return raw
        raise RuntimeError("404 در تست")

    globals()["http_json"] = fake_http
    globals()["DIVAR_POST_URL"] = orig_post

    state = {"seen": {}, "market": {}}
    sent = []
    globals()["send_ad"] = lambda ad, det, verdict: sent.append(ad["token"]) or True

    parsed = parse_rows({"list_widgets": ads})
    assert len(parsed) == 9, parsed

    cfg_test = dict(cfg)
    cfg_test["max_enrich_per_run"] = 25
    cfg_test["allowed_brands"] = ["پژو پارس", "207"]
    cfg_test["allowed_body_values"] = ["بدنه سالم، رنگ‌شدگی ندارد"]
    matches, stats = scan_and_match(cfg_test, state, parsed)
    # t1=2.0B, t2=2.3B, t3=2.1B, t8=2.0B → میانه=2.05B؛ فقط t1 و t8 زیر ۰.۹۸×میانه
    # t4 مدل ۱۴۰۰ رد؛ t5 و t7 بدنه «خط و خش جزئی» رد؛ t6 سمند = رد برند؛
    # t8 بدنه ندارد ولی توضیحاتش «بدون رنگ» است → از توضیحات قبول؛
    # t9 بدنه ندارد و توضیحاتش هم اشاره‌ای ندارد → نامشخص = رد؛ t2 و t3 بالای حد نسبت رد
    for ad, v in matches:
        send_ad(ad, {}, v)
    sent_tokens = [m[0]["token"] for m in matches]
    assert sent_tokens == ["t1", "t8"], (sent_tokens, stats)
    assert sent == ["t1", "t8"], sent
    assert state["market"], state

    globals()["http_json"] = orig_http
    globals()["DIVAR_POST_URL"] = orig_post
    print("SELFTEST OK — فیلترها: برند/بدنه/قیمت/مدل/کارکرد/میانه همه درست کار می‌کنند")
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("خطای کلی: %r" % e)
        raise
