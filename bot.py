#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
دیده‌بان آگهی‌های خودرو دیوار → کانال تلگرام (نقطه‌ی ورود)

هر اجرا آخرین آگهی‌های «سواری» دیوار را می‌گیرد و فقط آگهی‌هایی که
همه‌ی این شرط‌ها را دارند به کانال می‌فرستد:

  1) قیمت ≥ price_min_toman              (پیش‌فرض ۲,۰۰۰,۰۰۰,۰۰۰ تومان)
  2) کارکرد بین mileage_min_km و mileage_max_km   (۲,۰۰۰ تا ۱۰۰,۰۰۰)
  3) مدل ≥ year_min                      (پیش‌فرض ۱۴۰۱ یعنی بالای ۱۴۰۰)
  4) بدنه فقط «بدنه سالم، رنگ‌شدگی ندارد» (بی خط و خش) — از allowed_body_values
  5) فقط برندهای مجاز (allowed_brands) و قیمت پایین‌تر از میانه‌ی آگهی‌های مشابه

اجرای سراسری: درخواست جستجو فیلد شهر (city_ids) ندارد → نتایج از «کل ایران» است.
چند مخاطب: در TELEGRAM_CHAT_ID چند شناسه را با کاما جدا کن؛ به همه ارسال می‌شود.

اجرا:  python bot.py            (یک‌بار اجرا و خروج — مناسب cron و Actions)
تست:   python bot.py --selftest (بدون شبکه، با داده‌ی ساختگی)

ساختار کد در بسته‌ی divarbot/ است (نگهداری ماژولار)؛ این فایل فقط نقطه‌ی ورود است.
تنظیمات: config.json  |  توکن و chat_id از متغیرهای محیطی:
  TELEGRAM_BOT_TOKEN و TELEGRAM_CHAT_ID
فقط کتابخانه استاندارد پایتون — بدون pip.
"""

import sys

from divarbot.config import load_config
from divarbot.runner import run_once
from divarbot.selftest import selftest
from divarbot.utils import log


def main():
    cfg = load_config()
    if "--selftest" in sys.argv:
        return selftest(cfg)
    return run_once(cfg)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("خطای کلی: %r" % e)
        raise
