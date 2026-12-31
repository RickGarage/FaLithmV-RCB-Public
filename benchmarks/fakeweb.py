# -*- coding: utf-8 -*-
"""Deterministic offline replacement for WebClient.

The facts below are the *simulated web*: they are only reachable through the same
``search/fetch/wiki_article/get_json`` interface the real client offers, so the research
engine has to search, extract and vote exactly as it does online. No network is used.
"""
import re
from datetime import datetime, timedelta, timezone
import time
import urllib.parse

# country: capital, currency, language, population
WORLD = {
    "ژاپن": ("توکیو", "ین", "ژاپنی", "۱۲۵ میلیون نفر"),
    "فرانسه": ("پاریس", "یورو", "فرانسوی", "۶۸ میلیون نفر"),
    "آلمان": ("برلین", "یورو", "آلمانی", "۸۴ میلیون نفر"),
    "ایتالیا": ("رم", "یورو", "ایتالیایی", "۵۹ میلیون نفر"),
    "ترکیه": ("آنکارا", "لیر", "ترکی", "۸۵ میلیون نفر"),
    "مصر": ("قاهره", "پوند", "عربی", "۱۱۰ میلیون نفر"),
    "برزیل": ("برازیلیا", "رئال", "پرتغالی", "۲۱۵ میلیون نفر"),
    "روسیه": ("مسکو", "روبل", "روسی", "۱۴۴ میلیون نفر"),
    "چین": ("پکن", "یوان", "چینی", "۱۴۱۰ میلیون نفر"),
    "اسپانیا": ("مادرید", "یورو", "اسپانیایی", "۴۸ میلیون نفر"),
    "عراق": ("بغداد", "دینار", "عربی", "۴۵ میلیون نفر"),
    "ایران": ("تهران", "ریال", "فارسی", "۸۷ میلیون نفر"),
}
ARTICLES = {
    "پایتون": "پایتون یک زبان برنامه‌نویسی سطح بالا و همه‌منظوره است که خوانایی کد در آن اهمیت زیادی دارد.",
    "سیاه‌چاله": "سیاه‌چاله ناحیه‌ای از فضا است که گرانش آن چنان نیرومند است که حتی نور از آن نمی‌گریزد.",
    "فتوسنتز": "فتوسنتز فرایندی است که گیاهان با آن انرژی نور خورشید را به انرژی شیمیایی تبدیل می‌کنند و اکسیژن می‌سازند.",
    "لینوکس": "لینوکس یک هسته‌ی سیستم‌عامل متن‌باز است که نخستین بار توسط لینوس توروالدز منتشر شد.",
    "شطرنج": "شطرنج یک بازی فکری دو نفره است که روی صفحه‌ای با شصت و چهار خانه انجام می‌شود.",
    "دلفین": "دلفین یک پستاندار دریایی باهوش است که با پژواک صدا مسیر خود را پیدا می‌کند.",
}
from falithmv.places import IRAN, WORLD as CITIES


def _plain(s):
    return s.replace("\u200c", "").replace(" ", "")


class FakeWeb:
    """Same duck type as falithmv.web.WebClient."""

    def __init__(self, latency=0.0, fail=False):
        self.latency, self.fail = latency, fail
        self.errors, self.queries = [], []

    def search(self, query, providers=None, timeout=None):
        self.queries.append(query)
        if self.latency:
            time.sleep(self.latency)
        if self.fail:
            self.errors.append("simulated outage")
            return []
        out, p = [], _plain(query)
        for c, (cap, cur, lang, pop) in WORLD.items():
            if c in query:
                out += [
                    {"title": c, "url": "https://fa.wikipedia.org/wiki/" + c, "provider": "wikipedia",
                     "snippet": f"پایتخت {c} {cap} است. واحد پول {c} {cur} است. زبان رسمی {c} {lang} است. "
                                f"جمعیت {c} حدود {pop} است."},
                    {"title": f"آشنایی با {c}", "url": f"https://atlas.example/{c}", "provider": "duckduckgo",
                     "snippet": f"پایتخت {c} {cap} است. واحد پول {c} {cur} است. زبان رسمی {c} {lang} است. "
                                f"جمعیت {c} حدود {pop} است."}]
        for t, text in ARTICLES.items():
            if _plain(t) in p:
                out += [{"title": t, "url": "https://fa.wikipedia.org/wiki/" + t, "provider": "wikipedia", "snippet": text},
                        {"title": t, "url": "https://daneshnameh.example/" + t, "provider": "duckduckgo", "snippet": text}]
        return [h for h in out if not providers or h["provider"] in providers]

    def fetchable(self, url):
        return url.startswith("https://")

    def fetch(self, url):
        return None

    def wiki_article(self, title):
        return None

    def get_json(self, url, **_):
        if self.fail:
            raise OSError("simulated outage")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "geocoding" in url:
            name = q["name"][0]
            known = {w[0] for w in WORLD.values()} | {"شیراز", "تبریز", "مشهد", "اصفهان", "لندن", "رشت"}
            hit = name if name in IRAN + CITIES else next((k for k in known if k in name.split()), None)
            return {"results": [{"latitude": 1.0, "longitude": 2.0, "name": hit}]} if hit else {}
        days = int(re.search(r"forecast_days=(\d+)", url).group(1)) if "forecast_days=" in url else 2          # as many days as were asked for, dated like those of the service
        first = datetime.now(timezone(timedelta(hours=3, minutes=30))).date()
        return {"current": {"weather_code": 0, "temperature_2m": 21, "apparent_temperature": 20,
                            "relative_humidity_2m": 40, "wind_speed_10m": 9},
                "daily": {"time": [(first + timedelta(days=i)).isoformat() for i in range(days)], "temperature_2m_max": [24 + i for i in range(days)],
                          "temperature_2m_min": [12 + i for i in range(days)], "weather_code": [61 if i == 1 else 0 for i in range(days)]}}
