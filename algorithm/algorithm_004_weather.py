# -*- coding: utf-8 -*-
"""Algorithm(4): آب‌وهوا با Open-Meteo (رایگان، بدون کلید API)"""
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, tokens
from falithmv.horizon import FURTHEST, day_name, meant
from falithmv.intent import model
from falithmv.places import city_in

_KEY = re.compile(r"هواشناسی|هوا(?:یش|ش)?\b|آب ?و ?هوا|\bهوای?\b|دمای?\b|درجه حرارت|\bباران|\bبرف\b|چند درجه")
_TAKE_UMBRELLA = re.compile(r"(?:لازمه|لازم است|باید|نیازه|بهتره|میخواد) .*(?:چتر|کت|کاپشن|ژاکت|پالتو|بارونی|شال|لباس گرم) .*(?:بردارم|ببرم|بیارم|بیاورم|بپوشم)|چتر (?:لازم(?:ه|ه؟)?|بردارم|ببرم|میخواد|نیازه)")
_LOOKS = re.compile(r"(?:بارونی|بارانی|برفی|آفتابی|ابری|طوفانی|مه آلود|یخبندون)(?:ه| است| هست)?(?: |$)")
_NOISE = {"را", "رو", "صبح", "ظهر", "عصر", "شب", "روز", "روزهای", "منطقه", "پنج", "سه", "دو", "ده", "هفت", "آخر", "آینده", "این", "هفته", "ماه", "روزا", "روزها", "باز", "بازم", "حالا", "دیگه", "امشب", "آبوهوای", "آبوهوا", "هوا", "هوای", "دما", "دمای", "آب", "و", "امروز", "الان", "اکنون", "فردا", "چطور", "است",
          "چگونه", "چقدر", "چه", "چند", "درجه", "در", "توی", "تو", "شهر", "هست", "چیست", "آیا",
          "می‌آید", "میآید", "باران", "برف", "بارون", "خوب", "سرد", "گرم", "بود", "هم", "وضعیت", "برای"}
# چیزی که حال هوا یا کارِ مربوط به آن را می‌گوید، نه یک جا
_STATE = re.compile(r"(?:سرد|گرم|خنک|آفتابی|ابری|برفی|بارونی|بارانی|طوفانی|خوب|بد|عالی|لازم|چتر|کاپشن|کت|ژاکت|باد|بارندگی|آلوده|پیش ?بینی|گزارش|چک)(?:ه|ست|ه‌ست)?$|ن?می|[بن]\S{2,}م$")      # the last one: verbs like «بردارم»
_PLACE = re.compile(rf"(?:هوای|دمای|(?<![{L}])(?:تو|توی|در|شهر))\s+(?P<c>[{L}]+(?:\s+[{L}]+)?)")
WMO = {0: "آسمان صاف", 1: "تقریباً صاف", 2: "نیمه‌ابری", 3: "ابری", 45: "مه‌آلود", 48: "مه یخ‌زده",
       51: "نم‌نم باران", 53: "نم‌نم باران", 55: "نم‌نم باران", 61: "بارانی", 63: "بارانی",
       65: "باران شدید", 71: "برفی", 73: "برفی", 75: "برف شدید", 80: "رگبار", 81: "رگبار",
       82: "رگبار شدید", 95: "رعدوبرق", 96: "رعدوبرق و تگرگ", 99: "رعدوبرق و تگرگ"}

# «کرمان الان گرمه یا خنک», «بیرون سرده؟»: how it is somewhere, without the word for weather
_FEEL = r"(?:سرد|گرم|خنک|داغ|آفتابی|ابری|بارونی|بارانی|برفی|طوفانی|شرجی|یخبندون|آلوده|بارون|برف)(?:ه|ست| است| هست|تر(?:ه)?)?"
_OUTSIDE = re.compile(rf"(?<![{L}])(?:بیرون|هوا)(?![{L}]).*(?<![{L}]){_FEEL}(?![{L}])|(?<![{L}]){_FEEL} ?(?:بیرون|هوا)(?![{L}])")
_EITHER = re.compile(rf"{_FEEL} یا (?:نه|{_FEEL})(?![{L}])")
_FEEL = re.compile(rf"(?<![{L}]){_FEEL}(?![{L}])")
CITIES = set("تهران شیراز قم کرج یزد اهواز ساری تبریز مشهد رشت اصفهان کیش برلین لندن پاریس توکیو دبی نیویورک استانبول رم مادرید مسکو پکن".split())
TEHRAN = timezone(timedelta(hours=3, minutes=30))

# «الان بیرون چقدر گرمه»: how warm, not that it is warm. An exclamation mark makes it one of admiration
_HOW_MUCH = re.compile(rf"(?<![{L}])چقدر {_FEEL.pattern}")
_REPORT = re.compile(rf"^(?:(?:آخرین|گزارش|وضع|وضعیت|پیش ?بینی|جزییات|خبر|اخبار|لطفا)[{L}]* |(?!هوا)[{L}]+ )*(?:وضع |وضعیت )?(?:آب ?و ?هوا|هوا|هوای|هواشناسی)(?: (?:این|آخر|هفته|ماه|آینده|بعد|بعدی|امروز|فردا|امشب|الان))*$")
_EXCLAIMS = re.compile(r"^(?:(?:وای|به ?به|عجب|چه) )+هوا(?:یی|ی|ییه|ی خوبی|ی قشنگی|ی گندی)?(?: (?:امروز|شده|داره))?$")
_FEELS = re.compile(rf"^(?:(?:امروز|الان|امشب|اینجا|وای|عجب|چقدر|واقعا|چه) )*هوا(?: (?:امروز|الان|اینجا|امشب|خیلی|چقدر|بدجور|واقعا|یکم|یه کم|انقدر|عجیب|دیگه|داره))* (?!چطور|چجور|چگونه|خوبه؟)[{L}]+(?:ه|ست|میشه|شده|شد|یه|یی)(?: (?:امروز|الان|اینجا|امشب|ها|بابا|واقعا))?$")
_WHEN = r"(?:امروز|الان|امشب|فردا|پس ?فردا|شنبه|\S+شنبه|جمعه|(?:این |آخر |آخر این )هفته|بعد ?از ?ظهر|عصر|صبح)"
_FALLS = r"(?:بارش|بارندگی|تگرگ|برف|بارون|باران|طوفان|رعد|ریزش \S+)"
_WEAR = r"(?:کلاه|چتر|ژاکت|کت|کاپشن|پالتو|چکمه|صندل|شال(?: گردن)?|بارونی|بارانی|دستکش|گالش\S*|گرمکن|ضد ?آفتاب|عینک آفتابی|لباس گرم|لباس کلفت|آستین کوتاه)"
# requests in the form of a statement: a tag, a chance, two things to choose from, a need that depends on the sky
_TOLD_YET_ASKED = re.compile("|".join((
    rf"(?:{_FEEL.pattern}|{_FALLS}).*(?:مگر نه|مگه نه|درسته|اینطور نیست|نمیاد مگه)$",
    rf"احتمال (?:\S+ ){{0,2}}?{_FALLS}.*(?:هست|هس|وجود دارد|داره|دارد|چقدره?|چند درصده?)$|{_WHEN}.*احتمال (?:\S+ )?{_FALLS}",
    rf"هوا\S*(?: \S+){{0,3}} (?:چطور|چگونه|چجوری)\S*",
    rf"{_WHEN}.*{_WEAR}\S*(?: \S+){{0,3}} (?:لازم|احتیاج|نیاز) (?:دارم|داریم|میشه|می شود)$",
    rf"{_WEAR}\S*(?: \S+){{0,3}} یا .*(?:بپوشم|بردارم|ببرم|دارم)$|(?:بپوشم|بردارم|ببرم|دارم) یا .*{_WEAR}|یا {_WEAR}$|{_WHEN}.*{_WEAR}.*(?:لازم|احتیاج|نیاز) (?:دارم|داریم) یا .+$",
    r"(?:لباس|رخت)\S*.*(?:بند|بیرون).*خشک (?:کنم|میشه|می ?شود)",
)))
_NOT_THE_SKY = re.compile(r"(?:^| )(?:گفتن|میگن|می گویند|گفت|شنیدم|عروسی|مهمونی|مهمانی|مصاحبه|بخر\S*|مشکی|رنگ\S*)(?: |$)")
_LOOK_AFTER = re.compile(r"(?:^| )هوا(?:ی \S+|ت|م|ش|مون|تون|شون)(?: رو| را)? (?:\S+ )?(?:داشته باش|نگه ?دار)")      # «هوای همو داشته باشیم»: to look after someone
_NEWS = re.compile(r"^(?:\S+ )?(?:گفتن|گفته ?ان|میگن|شنیدم) ")      # «گفتن احتمال برف هست»: news, passed on
_PAST = re.compile(r"(?:^| )(?:\S+ (?<!خواهد )(?:بود|بودیم|بودم)|رفتم|رفتیم|گذشت|زدیم|کردیم|شد)(?: |$)")
_UMBRELLA = re.compile(r"چتر|بارون (?:میاد|میباره|می ?گیره)|بارونیه|بارانی است|باران میبارد|باران می آید")


def common_words():
    """واژه‌های رایجِ فارسی که نام شهر نیستند (واژگانِ مدلِ نیت منهای شهرهایی که در آن آمده‌اند)."""
    return model().vocabulary - CITIES


class Weather(BaseAlgorithm):
    number = 4
    name = "weather"
    intent = "weather"
    ceiling = 0.88
    slow = True
    description = "آب‌وهوای شهرها"
    priority = 12

    def match(self, ctx):
        if _LOOK_AFTER.search(ctx.plain):
            return 0.0
        if _TOLD_YET_ASKED.search(ctx.plain) and not _PAST.search(ctx.plain) and not _NOT_THE_SKY.search(ctx.plain) and (ctx.evidence.of("weather") >= 0.2 or re.search(r"هوا\S* .*(?:چطور|چگونه)", ctx.plain)):
            return 0.88
        if self._how_much(ctx):
            return 0.88
        if ctx.kind == "statement" and len(ctx.plain.split()) > 14 and not _LOOKS.search(ctx.plain):
            return 0.0                                                # «در آب و هوای ...» inside a long story
        if ctx.kind == "statement" and _NEWS.match(ctx.plain):
            return 0.0
        if ctx.kind == "statement" and _FEELS.match(ctx.plain):
            return 0.0                                                # «هوا خیلی گرمه» says it, nobody asked
        if ctx.evidence.best == "knowledge" and ctx.evidence.p >= 0.5 and ctx.evidence.of("weather") < 0.15:
            return 0.0                                                # «بارون چطور درست میشه», «آب تو چند درجه می‌جوشه»
        if ctx.kind == "statement" and _EXCLAIMS.match(ctx.plain):
            return 0.0                                                # «عجب هوایی» is admired, not asked for
        if _TAKE_UMBRELLA.search(ctx.plain):
            return 0.88
        if (ctx.kind == "question" or _EITHER.search(ctx.plain)) and _FEEL.search(ctx.plain) and (_OUTSIDE.search(ctx.plain) or city_in(ctx.plain)) and not _PAST.search(ctx.plain):
            return 0.88
        told = ctx.kind == "statement" and _PAST.search(ctx.plain)     # «دیروز هوا خوب بود رفتیم بیرون» چیزی نمی‌پرسد
        if ctx.kind != "statement" and _LOOKS.search(ctx.plain):
            return 0.88
        return 0.88 if _KEY.search(ctx.flat) and not told else 0.0

    @staticmethod
    def _how_much(ctx):
        """«بیرون چقدر سرد است» asks when it says where or when and nothing else; «هوا چقدر گرمه!» does not."""
        return bool(_HOW_MUCH.search(ctx.plain)) and "!" not in ctx.raw and len(ctx.plain.split()) <= 7 and ctx.evidence.of("weather") >= 0.5 and not (ctx.chat and ctx.chat.is_group and "؟" not in ctx.raw) \
            and bool(re.search(rf"(?<![{L}])(?:بیرون|{_WHEN})(?![{L}])", ctx.plain) or city_in(ctx.plain)) and not re.search(r"(?:^| )(?:وای|چه|عجب|هوا)(?: |$)", ctx.plain) and not _PAST.search(ctx.plain)

    def accepts(self, ctx):
        if self._how_much(ctx):
            return True
        if _LOOK_AFTER.search(ctx.plain) or ctx.kind == "statement" and _NEWS.match(ctx.plain):
            return False
        return ctx.kind != "statement" or bool(_TOLD_YET_ASKED.search(ctx.plain) and not _NOT_THE_SKY.search(ctx.plain)) or not _EXCLAIMS.match(ctx.plain) and bool(_EITHER.search(ctx.plain)) or not (_FEELS.match(ctx.plain) or _EXCLAIMS.match(ctx.plain)) and bool(_KEY.search(ctx.flat) or _TAKE_UMBRELLA.search(ctx.plain))

    @staticmethod
    def _city(ctx):
        """(شهر، آیا کاربر جایی را صریح گفته). «فردا چتر ببرم؟» شهری ندارد، پس نباید «چتر ببرم» را شهر بگیریم."""
        m = _PLACE.search(ctx.flat)
        named = m and [t for t in tokens(m.group("c")) if t not in _NOISE and not _STATE.match(t) and (t not in common_words() or city_in(t) or city_in(m.group("c")))]
        if named:
            return " ".join(named[:2]), True
        known = city_in(ctx.flat)
        if known:
            return known, True
        words = [t for t in (x.replace("\u200c", "") for x in tokens(ctx.formal))
                 if t not in _NOISE and not _STATE.match(t) and t not in common_words()]
        return (" ".join(words[:2]) or None), False

    def run(self, ctx):
        city, explicit = self._city(ctx)
        before = ctx.extra["focus"]
        today = datetime.now(TEHRAN).date()
        span = meant(ctx.plain, today)
        ctx.extra["when"] = ctx.plain if span else ""
        if city is None and before.kind == "weather" and before.city:   # «چتر ببرم؟» بعد از هوای شیراز، درباره‌ی شیراز است
            city = before.city
            if not re.search(r"امروز|الان|اکنون|امشب", ctx.formal):
                ctx.extra["when"] = ctx.extra["when"] or before.when
                span = span or meant(before.when, today)
        if city is None and ctx.chat:
            city = ctx.chat.memory.get("city")       # شهری که خودِ کاربر در همین گفتگو گفته
        if span and (span.first < 0 or span.first > FURTHEST):       # the present weather would be a wrong answer to that
            return Result(ctx.say("weather_past" if span.first < 0 else "weather_far", "پیش‌بینی برای آن زمان در دست نیست."), 0.6, "no_answer", data={"key": "weather_limit"})
        assumed = city is None
        city = city or "تهران"
        ctx.step(f"شهر: {city}")
        if not self.cfg.web_enabled:
            return Result(ctx.say("weather_down", "جستجوی آنلاین خاموش است."), 0.0, "no_answer")
        try:
            return self._forecast(ctx, city, assumed, explicit, span, today)
        except (OSError, ValueError, KeyError) as e:
            ctx.step(f"هواشناسی در دسترس نیست: {type(e).__name__}")
            return Result(ctx.say("weather_down", "الان به سرویس هواشناسی دسترسی ندارم."), 0.0, "error")

    def _geocode(self, city):
        return self.web.get_json("https://geocoding-api.open-meteo.com/v1/search?" +
                                 urllib.parse.urlencode({"name": city, "count": 1, "language": "fa", "format": "json"}))

    @staticmethod
    def _days(daily, span, today):
        """The days of the forecast that were asked for, found by their date; a day the service does not give is left out, never guessed."""
        wanted = {(today + timedelta(days=i)).isoformat(): today + timedelta(days=i) for i in range(span.first, min(span.last, FURTHEST) + 1)}
        rows = zip(daily["time"], daily["weather_code"], daily["temperature_2m_min"], daily["temperature_2m_max"])
        return [{"day": wanted[t], "code": c, "lo": round(lo), "hi": round(hi)} for t, c, lo, hi in rows if t in wanted and None not in (c, lo, hi)]

    def _forecast(self, ctx, city, assumed, explicit, span, today):
        geo = self._geocode(city)
        if not geo.get("results") and " " in city:             # «شیراز خوبه» -> «شیراز»
            geo = self._geocode(city.split()[0])
        # «گزارش ماهانه وضع هوا», «فردا باران می‌بارد» are wishes in the form of a statement; «امسال برف زود اومد» is not
        wish = ctx.kind != "statement" or _REPORT.match(ctx.plain) or ctx.evidence.of("weather") >= 0.84 and not _PAST.search(ctx.plain)
        if not geo.get("results") and not explicit and (wish and not (ctx.chat and ctx.chat.is_group) or not _KEY.search(ctx.flat)):
            geo, assumed = self._geocode("تهران"), True          # واژه‌ی ناشناس شهر نبود; members of a group talking to each other get no guess
        if not geo.get("results") and not wish and "؟" not in ctx.raw:
            return None                                          # «امسال برف زود اومد» tells something and names no city
        if not geo.get("results"):
            return Result(ctx.say("no_city", f"شهری به نام «{city}» پیدا نکردم.", c=city), 0.2, "no_answer")
        g = geo["results"][0]
        q = {"latitude": g["latitude"], "longitude": g["longitude"], "timezone": "auto",
             "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
             "daily": "temperature_2m_max,temperature_2m_min,weather_code", "forecast_days": min(span.last if span else 0, FURTHEST) + 1}
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)
        d = self.web.get_json(url)
        name = g.get("name", city)
        src = [{"title": "Open-Meteo", "url": "https://open-meteo.com", "domain": "open-meteo.com"}]
        if span:
            days = self._days(d["daily"], span, today)
            if not days:
                return Result(ctx.say("weather_far", "پیش‌بینی برای آن زمان در دست نیست."), 0.6, "no_answer", data={"key": "weather_limit"})
            lo, hi, wet = min(x["lo"] for x in days), max(x["hi"] for x in days), [x for x in days if x["code"] >= 51]
            code = max((x["code"] for x in days), key=lambda c: (c >= 51, c))
            if span.first == span.last:
                txt = ctx.say("weather_day", w=span.name, c=name, d=WMO.get(code, "متغیر"), lo=lo, hi=hi, default=f"{span.name} هوای {name} {WMO.get(code, 'متغیر')} است؛ کمینه {lo} و بیشینه {hi} درجه.")
            else:
                rain = "، ".join(f"{day_name(x['day'])} {WMO.get(x['code'], 'متغیر')}" for x in wet[:4])
                txt = ctx.say("weather_wet" if wet else "weather_dry", w=span.name, c=name, r=rain, lo=lo, hi=hi, default=f"{span.name} دمای {name} بین {lo} تا {hi} درجه است. " + (rain or "بارشی پیش‌بینی نشده."))
                if span.last > FURTHEST:
                    txt += " " + ctx.say("weather_partly", "بیشتر از این را پیش‌بینی ندارم.")
        else:
            c = d["current"]
            txt = ctx.say("weather_now", c=name, d=WMO.get(c["weather_code"], "متغیر"), t=round(c["temperature_2m"]),
                          f=round(c["apparent_temperature"]), h=round(c["relative_humidity_2m"]),
                          b=round(c["wind_speed_10m"]), default=f"هوای {name} اکنون {WMO.get(c['weather_code'], 'متغیر')} و دما "
                   f"{round(c['temperature_2m'])} درجه‌ی سانتی‌گراد است (احساس‌شده {round(c['apparent_temperature'])}). "
                   f"رطوبت {round(c['relative_humidity_2m'])}٪ و سرعت باد {round(c['wind_speed_10m'])} کیلومتر بر ساعت.")
            code = d["daily"]["weather_code"][0] if d.get("daily") else c["weather_code"]
        if _UMBRELLA.search(ctx.plain):
            txt = ctx.say("umbrella_yes" if code >= 51 else "umbrella_no", "چتر لازم است." if code >= 51 else "چتر لازم نیست.") + " " + txt
        if assumed:
            txt += " " + ctx.say("weather_assumed", "(شهری نگفتید؛ تهران را در نظر گرفتم.)")
        return Result(txt, 0.95, sources=src, data={"city": name, "focus": {"subject": name, "city": name, "kind": "weather", "source": "open-meteo.com", "relation": "", "value": "", "when": ctx.extra["when"]}, "lat": g["latitude"], "lon": g["longitude"]})
