# -*- coding: utf-8 -*-
"""تست آفلاین کل خط لوله با داده‌ی ساختگی (بدون شبکه)."""

from . import scanner
from .divar import DIVAR_SEARCH_URL, parse_rows


def selftest(cfg):
    def row(token, title, price_text, km_text):
        return {"widget_type": "POST_ROW",
                "data": {"token": token, "title": title,
                         "middle_description_text": price_text,
                         "top_description_text": km_text,
                         "subtitle": ""},
                "action": {"payload": {"web_info": {"city_persian": "تهران"}}}}

    ads = [
        row("t1", "پژو ۲۰۷، مدل ۱۴۰۲", "۲٬۰۰۰٬۰۰۰٬۰۰۰", "۴۰٬۰۰۰"),
        row("t2", "پژو ۲۰۷، مدل ۱۴۰۲", "۳٬۰۰۰٬۰۰۰٬۰۰۰", "۳۰٬۰۰۰"),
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
        "t2": detail("پژو ۲۰۷", "۱۴۰۲", "۳۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۳۰۰۰۰۰۰۰۰۰"),
        "t3": detail("پژو ۲۰۷", "۱۴۰۲", "۵۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۱۰۰۰۰۰۰۰۰"),
        "t4": detail("پژو پارس", "۱۴۰۰", "۸۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۴۰۰۰۰۰۰۰۰"),
        "t5": detail("پژو پارس", "۱۴۰۲", "۲۰٬۰۰۰ کیلومتر", "خط و خش جزئی", "۲۹۰۰۰۰۰۰۰۰"),
        "t6": detail("سمند EF7", "۱۴۰۲", "۶۰٬۰۰۰ کیلومتر", "بدنه سالم، رنگ‌شدگی ندارد", "۲۵۰۰۰۰۰۰۰۰"),
        "t7": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "خط و خش جزئی", "۲۰۵۰۰۰۰۰۰۰"),
        "t8": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "", "۲۰۰۰۰۰۰۰۰۰", "بدون رنگ و بدون خط و خش، کارکرد واقعی"),
        "t9": detail("پژو ۲۰۷", "۱۴۰۲", "۴۵٬۰۰۰ کیلومتر", "", "۲۰۰۰۰۰۰۰۰۰", "فروش فوری، معاوضه هم می‌کنم"),
    }

    orig_http = scanner.http_json

    def fake_http(url, payload=None, attempts=3):
        if url == DIVAR_SEARCH_URL:
            return {"list_widgets": ads}
        for token, raw in details.items():
            if url.endswith("/" + token):
                return raw
        raise RuntimeError("404 در تست")

    scanner.http_json = fake_http
    try:
        state = {"seen": {}, "market": {}}
        sent = []

        def fake_send(ad, det, verdict):
            sent.append(ad["token"])
            return True

        parsed = parse_rows({"list_widgets": ads})
        assert len(parsed) == 9, parsed

        cfg_test = dict(cfg)
        cfg_test["max_enrich_per_run"] = 25
        cfg_test["allowed_brands"] = []
        cfg_test["allowed_body_values"] = ["بدنه سالم، رنگ‌شدگی ندارد"]
        matches, stats = scanner.scan_and_match(cfg_test, state, parsed)
        # t1=2.0B, t2=3.0B, t3=2.1B, t8=2.0B → میانه=2.05B؛ t1، t3 و t8 زیر ۱.۲۵×میانه
        # t4 مدل ۱۴۰۰ رد؛ t5 و t7 بدنه «خط و خش جزئی» رد؛ t6 با نمونه‌ی بازار کم رد می‌شود؛
        # t8 بدنه ندارد ولی توضیحاتش «بدون رنگ» است → از توضیحات قبول؛
        # t9 بدنه ندارد و توضیحاتش هم اشاره‌ای ندارد → نامشخص = رد؛ t2 بالای حد نسبت رد
        sent_tokens = [m[0]["token"] for m in matches]
        assert stats["rej_brand"] == 0, stats
        assert sent_tokens == ["t1", "t3", "t8"], (sent_tokens, stats)
        for ad, v in matches:
            fake_send(ad, {}, v)
        assert sent == ["t1", "t3", "t8"], sent
        assert state["market"], state
    finally:
        scanner.http_json = orig_http

    print("SELFTEST OK — فیلتر برند غیرفعال است و بقیه‌ی فیلترها درست کار می‌کنند")
    return 0
