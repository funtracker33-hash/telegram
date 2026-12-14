# -*- coding: utf-8 -*-
"""مسیرهای پروژه و بارگذاری config.json.

مسیرها نسبت به ریشه‌ی مخزن حل می‌شوند (یک پوشه بالاتر از این بسته).
"""

import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
STATE_PATH = os.path.join(BASE_DIR, "data", "state.json")


def load_config():
    """خواندن config.json از ریشه‌ی مخزن."""
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)
