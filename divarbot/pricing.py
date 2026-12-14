# -*- coding: utf-8 -*-
"""قیمت منصفانه: مقایسه با میانه‌ی نمونه‌های مشابه (همان مدل)."""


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
