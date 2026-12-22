# -*- coding: utf-8 -*-
"""Algorithm(4): آب‌وهوا با Open-Meteo (رایگان، بدون کلید API)"""
import re
import urllib.parse
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import tokens

_KEY = re.compile(r"هوا(?:یش|ش)?\b|آب ?و ?هوا|\bهوای?\b|دمای?\b|\bباران|\bبرف\b|چند درجه")
_NOISE = {"آبوهوای", "آبوهوا", "هوا", "هوای", "دما", "دمای", "آب", "و", "امروز", "الان", "اکنون", "فردا", "چطور", "است",
          "چگونه", "چقدر", "چه", "چند", "درجه", "در", "توی", "تو", "شهر", "هست", "چیست", "آیا",
          "می‌آید", "میآید", "باران", "برف", "بارون", "خوب", "سرد", "گرم", "بود", "هم", "وضعیت", "برای"}
WMO = {0: "آسمان صاف", 1: "تقریباً صاف", 2: "نیمه‌ابری", 3: "ابری", 45: "مه‌آلود", 48: "مه یخ‌زده",
       51: "نم‌نم باران", 53: "نم‌نم باران", 55: "نم‌نم باران", 61: "بارانی", 63: "بارانی",
       65: "باران شدید", 71: "برفی", 73: "برفی", 75: "برف شدید", 80: "رگبار", 81: "رگبار",
       82: "رگبار شدید", 95: "رعدوبرق", 96: "رعدوبرق و تگرگ", 99: "رعدوبرق و تگرگ"}


class Weather(BaseAlgorithm):
    number = 4
    name = "weather"
    intent = "weather"
    slow = True
    description = "آب‌وهوای شهرها"
    priority = 12

    def match(self, ctx):
        return 0.88 if _KEY.search(ctx.flat) else 0.0

    def _city(self, ctx):
        words = [t for t in tokens(ctx.formal) if t not in _NOISE and t.replace("\u200c", "") not in _NOISE]
        return " ".join(words[:2]) or None

    def run(self, ctx):
        city = self._city(ctx)
        if city is None and ctx.chat:
            city = ctx.chat.memory.get("city")       # شهری که خودِ کاربر در همین گفتگو گفته
        assumed = city is None
        city = city or "تهران"
        ctx.step(f"شهر: {city}")
        if not self.cfg.web_enabled:
            return Result(ctx.say("weather_down", "جستجوی آنلاین خاموش است."), 0.0, "no_answer")
        try:
            return self._forecast(ctx, city, assumed)
        except (OSError, ValueError, KeyError) as e:
            ctx.step(f"هواشناسی در دسترس نیست: {type(e).__name__}")
            return Result(ctx.say("weather_down", "الان به سرویس هواشناسی دسترسی ندارم."), 0.0, "error")

    def _forecast(self, ctx, city, assumed):
        geo = self.web.get_json("https://geocoding-api.open-meteo.com/v1/search?" +
                                urllib.parse.urlencode({"name": city, "count": 1, "language": "fa", "format": "json"}))
        if not geo.get("results"):
            return Result(ctx.say("no_city", f"شهری به نام «{city}» پیدا نکردم.", c=city), 0.2, "no_answer")
        g = geo["results"][0]
        tomorrow = "فردا" in ctx.formal
        q = {"latitude": g["latitude"], "longitude": g["longitude"], "timezone": "auto",
             "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
             "daily": "temperature_2m_max,temperature_2m_min,weather_code", "forecast_days": 2}
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
        d = self.web.get_json(url)
        name = g.get("name", city)
        src = [{"title": "Open-Meteo", "url": "https://open-meteo.com", "domain": "open-meteo.com"}]
        if tomorrow:
            dl = d["daily"]
            txt = ctx.say("weather_tomorrow", c=name, d=WMO.get(dl["weather_code"][1], "متغیر"),
                          lo=round(dl["temperature_2m_min"][1]), hi=round(dl["temperature_2m_max"][1]), default=f"فردا در {name} هوا {WMO.get(dl['weather_code'][1], 'متغیر')} است؛ "
                   f"کمینه‌ی دما {round(dl['temperature_2m_min'][1])} و بیشینه {round(dl['temperature_2m_max'][1])} "
                   f"درجه‌ی سانتی‌گراد.")
        else:
            c = d["current"]
            txt = ctx.say("weather_now", c=name, d=WMO.get(c["weather_code"], "متغیر"), t=round(c["temperature_2m"]),
                          f=round(c["apparent_temperature"]), h=round(c["relative_humidity_2m"]),
                          b=round(c["wind_speed_10m"]), default=f"هوای {name} اکنون {WMO.get(c['weather_code'], 'متغیر')} و دما "
                   f"{round(c['temperature_2m'])} درجه‌ی سانتی‌گراد است (احساس‌شده {round(c['apparent_temperature'])}). "
                   f"رطوبت {round(c['relative_humidity_2m'])}٪ و سرعت باد {round(c['wind_speed_10m'])} کیلومتر بر ساعت.")
        if assumed:
            txt += " " + ctx.say("weather_assumed", "(شهری نگفتید؛ تهران را در نظر گرفتم.)")
        return Result(txt, 0.95, sources=src, data={"city": name, "lat": g["latitude"], "lon": g["longitude"]})
