# -*- coding: utf-8 -*-
"""حافظه‌ی دائمی: آگهی‌های دیده‌شده + نمونه‌های قیمت بازار در data/state.json."""

import json
import os
import time

from .config import STATE_PATH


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
