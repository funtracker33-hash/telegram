# -*- coding: utf-8 -*-
"""ابزارهای عمومی: لاگ، اعداد فارسی، یکدست‌سازی متن و درخواست HTTP با تلاش مجدد."""

import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://divar.ir",
    "Referer": "https://divar.ir/",
}

FA2EN = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
JUNK_RE = re.compile(r"[\u200c\u200f\u200e\s،٬٬.:\u061b;()\-—–]")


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
