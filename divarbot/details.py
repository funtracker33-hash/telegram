# -*- coding: utf-8 -*-
"""جزئیات هر آگهی: برند/مدل، سال، کارکرد، بدنه، قیمت، شهر، عکس و متن توضیحات."""

from .utils import log, squash, to_int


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
        elif "سال تولید" in t or t == "مدل":
            out["year"] = v.split(" - ")[0].strip()
        elif "کارکرد" in t:
            out["km"] = to_int(v)
        elif t == "بدنه":
            out["body"] = v
        elif "قیمت" in t and out["price"] is None:
            out["price"] = to_int(v)
        elif "شهر" in t and not out["city"]:
            out["city"] = v

    # جایگزین: نام شهر در کلید top-level پاسخ جزئیات دیوار است.
    if not out["city"]:
        c = raw.get("city")
        if isinstance(c, dict):
            out["city"] = c.get("name") or c.get("fa_name") or c.get("slug") or ""
        elif isinstance(c, str):
            out["city"] = c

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


def debug_dump(raw):
    """لاگ ساختار اولین آگهی برای عیب‌یابی."""
    log("DIAG: کلیدهای پاسخ جزئیات: %s" % list(raw.keys()))
    for title, value in list(iter_pairs(raw))[:20]:
        log("DIAG: %r -> %r" % (title, value))
    schema = (raw.get("seo") or {}).get("post_seo_schema") or {}
    log("DIAG: city=%r" % (raw.get("city"),))
    log("DIAG: seo price=%r odo=%r" % (
        (schema.get("offers") or {}).get("price"),
        (schema.get("mileageFromOdometer") or {}).get("value")))
