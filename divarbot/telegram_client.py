# -*- coding: utf-8 -*-
"""ارسال به تلگرام: پیام آگهی، تست اتصال و پشتیبانی چند مخاطب (chat_id با کاما)."""

import os

from .utils import http_json, log

TG_URL = "https://api.telegram.org/bot{token}/{method}"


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
