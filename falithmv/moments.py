# -*- coding: utf-8 -*-
"""Questions about time that the present clock does not answer: how long until noon, what the 25th falls on, Tehran against Tokyo.

«ساعت» and «روز» stand in all of them, and telling the time then sounds sure and is wrong. ``special`` works the question out from
its numbers, days and places. When it asks for something no calendar holds (sunset, the start of a match, Easter), it says so with
``UNKNOWN``. None means that the question is about now and the plain clock is right.
"""
import re
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .fa_text import L, plain
from .places import IRAN, city_in

UNKNOWN = "unknown"
TEHRAN = timezone(timedelta(hours=3, minutes=30))
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
MONTHS = "فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند".split()
GREGORIAN = {"ژانویه": 1, "فوریه": 2, "مارس": 3, "مارچ": 3, "آوریل": 4, "آپریل": 4, "ژوئن": 6, "ژوئیه": 7, "جولای": 7, "اوت": 8, "آگوست": 8, "سپتامبر": 9, "اکتبر": 10, "نوامبر": 11, "دسامبر": 12}
_B, _E = rf"(?<![{L}\d])", rf"(?![{L}\d])"
_ZONES = {
    "Europe/London": "لندن انگلیس انگلستان بریتانیا", "UTC": "گرینویچ", "Europe/Paris": "پاریس فرانسه", "Europe/Berlin": "برلین آلمان هامبورگ مونیخ فرانکفورت", "Europe/Rome": "رم ایتالیا میلان ونیز",
    "Europe/Madrid": "مادرید اسپانیا بارسلونا", "Europe/Amsterdam": "آمستردام هلند", "Europe/Brussels": "بروکسل بلژیک", "Europe/Vienna": "اتریش", "Europe/Zurich": "سوئیس ژنو زوریخ",
    "Europe/Stockholm": "استکهلم سوئد", "Europe/Oslo": "اسلو نروژ", "Europe/Copenhagen": "کپنهاگ دانمارک", "Europe/Helsinki": "هلسینکی فنلاند", "Europe/Athens": "آتن یونان",
    "Europe/Istanbul": "استانبول ترکیه آنکارا ازمیر آنتالیا", "Europe/Moscow": "مسکو", "Asia/Dubai": "دبی امارات ابوظبی", "Asia/Qatar": "دوحه قطر", "Asia/Riyadh": "ریاض عربستان مکه مدینه", "Asia/Kuwait": "کویت",
    "Asia/Baghdad": "بغداد عراق کربلا نجف", "Asia/Kabul": "کابل افغانستان هرات", "Asia/Tashkent": "تاشکند ازبکستان", "Asia/Baku": "باکو", "Asia/Tbilisi": "تفلیس گرجستان", "Asia/Yerevan": "ایروان ارمنستان",
    "Asia/Karachi": "کراچی پاکستان لاهور", "Asia/Kolkata": "دهلی بمبئی هند هندوستان", "Asia/Shanghai": "پکن چین شانگهای", "Asia/Hong_Kong": "هنگ‌کنگ", "Asia/Tokyo": "توکیو ژاپن", "Asia/Seoul": "سئول", "Asia/Bangkok": "بانکوک تایلند",
    "Asia/Singapore": "سنگاپور", "Asia/Kuala_Lumpur": "کوالالامپور مالزی", "Africa/Cairo": "قاهره مصر", "Australia/Sydney": "سیدنی", "Australia/Melbourne": "ملبورن",
    "America/New_York": "نیویورک واشنگتن بوستون", "America/Chicago": "شیکاگو", "America/Los_Angeles": "لس‌آنجلس کالیفرنیا", "America/Toronto": "تورنتو مونترال", "America/Vancouver": "ونکوور"}
# names of regions of the USA as they are said in Persian; the reply names the region, so that nobody takes it for another one
_REGIONS = [(re.compile(rf"(?:منطقه|زمان|وقت|ساعت|ساحل)[{L} ]{{0,22}}?{_B}(?:{w}){_E}"), z, name) for w, z, name in (
    ("شرقی", "America/New_York", "شرق آمریکا"), ("مرکزی", "America/Chicago", "مرکز آمریکا"), ("کوه|کوهستانی", "America/Denver", "منطقه‌ی کوهستانی آمریکا"), ("غربی|اقیانوس آرام", "America/Los_Angeles", "غرب آمریکا"),
    ("خلیج فارس", "Asia/Dubai", "دبی"))]
_ZONE_OF = {plain(n).replace(" ", ""): (z, n) for z, names in _ZONES.items() for n in names.split()}
_ZONE_OF["هنککنک"] = ("Asia/Hong_Kong", "هنگ‌کنگ")
_FAR = re.compile(rf"{_B}(?P<n>{'|'.join(sorted((re.escape(k) for k in _ZONE_OF), key=len, reverse=True))}|هنگ کنگ|لس آنجلس){_E}")
_NEAR = re.compile(rf"{_B}(?:اینجا|ایران|تهران|{'|'.join(re.escape(plain(c)) for c in IRAN if len(c) > 3)}|بندر ?عباس|قم|یزد|رشت|کرج|ساری){_E}")

_ONES = dict(zip("یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده".split(), range(1, 20))) | {"شیش": 6, "پونزده": 15, "شونزده": 16, "هیفده": 17, "هیجده": 18}
_TENS = {"بیست": 20, "سی": 30, "چهل": 40, "پنجاه": 50}
_NTH = {w + "م": n for w, n in {**_ONES, **_TENS}.items()} | {"اول": 1, "یکم": 1, "دوم": 2, "سوم": 3, "سی ام": 30, "سیم": 30}
_one = "|".join(sorted(_ONES, key=len, reverse=True))
_nth = "|".join(sorted(_NTH, key=len, reverse=True))
_NTH_DAY = re.compile(rf"{_B}(?:(?P<t>بیست|سی) و )?(?P<o>{_nth})(?P<in>ین)?{_E}|{_B}(?P<d>[12]?\d|3[01]) ?(?:ام|م){_E}")
_NUMBER = re.compile(rf"{_B}(?:(?P<t>بیست|سی|چهل|پنجاه) و )?(?P<o>{_one}){_E}|{_B}(?P<x>بیست|سی|چهل|پنجاه){_E}")
_WEEKDAY = re.compile(rf"{_B}(یک|دو|سه|چهار|پنج|پن)? ?شنبه|{_B}جمعه")
_ORDER = {"یک": 6, "دو": 0, "سه": 1, "چهار": 2, "پنج": 3, "پن": 3, None: 5}


def digits(text):
    """Numbers as figures, ordinals as «25#», «دومین» as «2~», weekdays as «w3»: afterwards every rule is short."""
    p = re.sub(r"[؟?!.,،؛\u200c]+", " ", plain(text))
    p = re.sub(r"\s+", " ", re.sub(rf"{_B}(?:یا )?نه$|یا نه{_E}", " ", p)).strip()
    p = _WEEKDAY.sub(lambda m: "w4" if "جمعه" in m.group() else f"w{_ORDER[m.group(1)]}", re.sub(r"چند ?شنبه", "کدام‌روز", p))
    p = re.sub(rf"{_B}نه(?! (?:صبح|شب|و|بعد|ساعت|دقیقه|روز|هفته|ماه|عصر|است|باشد|بشه|شب){_E})(?<!ساعت نه){_E}", " ", p)
    p = _NTH_DAY.sub(lambda m: f"{m.group('d') or _TENS.get(m.group('t'), 0) + _NTH[m.group('o')]}{'~' if m.group('in') else '#'}", p)
    p = re.sub(rf"{_B}(اول|دوم|سوم)ین{_E}", lambda m: f"{_NTH[m.group(1)]}~", p)
    return _NUMBER.sub(lambda m: str(_TENS[m.group("x")] if m.group("x") else _TENS.get(m.group("t"), 0) + _ONES[m.group("o")]), p)


_PART = r"صبح|بامداد|ظهر|بعد ?از ?ظهر|عصر|غروب|شب"
_HOUR = re.compile(rf"{_B}(?:ساعت )?(?P<h>[01]?\d|2[0-4])(?::(?P<c>[0-5]\d)| و (?:(?P<half>نیم)|(?P<quarter>ربع)|(?P<m>\d{{1,2}})(?: دقیقه)?))? ?(?P<part>{_PART})?{_E}(?! ?(?:ساعت|دقیقه|روز|هفته|ماه|[#~]))")
_LEFT = r"(?:نزدیک|مونده|مانده|موندست|مونده ?ست|باقی|دیگه|دیگر|فاصله|وقت دار|طول)"
_UNTIL = re.compile(rf"(?:چند|چقدر|چه قدر)(?: ?(?P<u>ساعت|دقیقه|ثانیه|روز|هفته|وقت))?.*{_LEFT}|{_LEFT}.*(?:چند|چقدر)")
_GAP = re.compile(r"(?:فاصله|اختلاف|تفاوت) ?(?:ی )?(?:زمانی|ساعت)|(?:چقدر|چند ساعت) (?:جلو|عقب|اختلاف|فاصله)|فاصله زمانی")
_ASKS_HOUR = re.compile(r"ساعت (?:\S+ ){0,4}?چند|چه ساعتی|چند (?:است|میشه|می شود|هست)|چنده")
_NOT_ON_A_CLOCK = re.compile(rf"{_B}(?:غروب (?:خورشید|آفتاب)|طلوع|اذان|مسابقه|بازی|کنسرت|جلسه|کلاس|پرواز|قطار|شروع می ?شو?[ده]|شروع میشه|(?:باز|تعطیل) می ?(?:شه|شود)|عید پاک|شعبان|رمضان|محرم|صفر|عاشورا|تاسوعا|عید (?:فطر|قربان|غدیر)|"
                             rf"(?:بلند|کوتاه) ?ترین (?:روز|شب)|تعطیلات? بعدی|تولد[{L}]*|سالگرد[{L}]*|(?:روز (?:پدر|مادر|زن|مرد|معلم))){_E}")
_CHANGE = re.compile(r"(?:منطقه|گوشی|دستگاه|سیستم).*(?:تغییر (?:بد[هی]|دهید|بدید)|تنظیم کن|عوض کن)|جای منطقه زمانی")
_CONVERT = re.compile(r"(?:تبدیل|تغییر) (?:کنی?|بد[هی])")
_SEVERAL_ZONES = re.compile(rf"{_B}(?:آمریکا|امریکا|کانادا|استرالیا|روسیه|برزیل){_E}")
# «چه ساعتی بهتره زنگ بزنم», «پنج ساعت جلوتر از گرینویچ»: advice and sums, not a clock
_BEYOND = re.compile(rf"\d+ ساعت (?:جلو|عقب)|{_B}بهتره?{_E}|کدام منطقه|کدوم منطقه|منطقه ?های? زمانی دیگر|از نیمه شب گذشته|روز(?:ه|ه است)? چه ماهی|\d~ هفته|{_B}هزار{_E}")
_AT_START = re.compile(r"^(?:(?:آیا|ایا|به|من|بگو|نشان|بده|روز|امروز|تاریخ|که|میدونی|می دونی|لطفا|خب|راستی|امسال|این|ماه|حالا|پس|یعنی) )*$")
YES_NO = re.compile(rf"^(?:آیا |ایا )?(?:(?:تاریخ )?امروز )?(?:کریسمس )?\d{{1,2}}# ?(?:(?:این )?ماه[هی]?|(?:{'|'.join(MONTHS)}))? ?(?:ماه )?(?:آخر هفته|w\d|$|است|هست|ه$)|چند (?:دقیقه|ساعت) (?:مونده )?(?:به|تا) \d")
_BOTH = re.compile(r"(?:تاریخ|روز) و (?:زمان|ساعت)|ساعت و تاریخ|روز و ساعتی")


def places(p):
    """[(position, zone, name)] in the order they are said; a place in Iran stands for Tehran time."""
    out = [(m.start(), *_ZONE_OF[{"هنگ کنگ": "هنگکنگ", "لس آنجلس": "لسآنجلس"}.get(m.group("n"), m.group("n"))]) for m in _FAR.finditer(p)]
    out += [(m.start(), z, name) for rx, z, name in _REGIONS for m in rx.finditer(p)]
    out += [(m.start(), "", m.group()) for m in _NEAR.finditer(p)]
    return sorted(x for x in out if x[1] or x[2] != "ایران" or "زمان" in p or "ساعت" in p)


_ZONE_OF.update({"هنگکنگ": ("Asia/Hong_Kong", "هنگ‌کنگ"), "لسآنجلس": ("America/Los_Angeles", "لس‌آنجلس")})


def zone(name):
    try:
        return ZoneInfo(name) if name else TEHRAN
    except ZoneInfoNotFoundError:                  # Windows without the tzdata package
        return None


def _hour(m):
    """(hour, minute) of a match of ``_HOUR``."""
    h, part = int(m.group("h")), (m.group("part") or "").replace(" ", "")
    minute = int(m.group("c") or m.group("m") or 0) or 30 * bool(m.group("half")) + 15 * bool(m.group("quarter"))
    if h < 12 and (part in ("بعدازظهر", "عصر", "غروب") or part == "شب" and h >= 5 or part == "ظهر" and h < 4):
        h += 12
    return (0 if h == 24 or h == 12 and part in ("شب", "بامداد") else h), minute


def span(seconds):
    """«۲ ساعت و ۱۵ دقیقه»"""
    minutes = round(abs(seconds) / 60)
    parts = [f"{minutes // 60} ساعت"] * bool(minutes // 60) + [f"{minutes % 60} دقیقه"] * bool(minutes % 60)
    return " و ".join(parts) or "کمتر از یک دقیقه"


def special(now, text, jalali, find):
    """(key, slots, plain sentence) | UNKNOWN | None. ``jalali(y, m, d)`` and ``find(now, day, month, year)`` are the calendar of the caller."""
    p = digits(text)
    if _BEYOND.search(p):
        return UNKNOWN
    return _clock(now, p) or _calendar(now, p, jalali, find) or (UNKNOWN if _NOT_ON_A_CLOCK.search(p) or _CHANGE.search(p) else None)


# ---------------------------------------------------------------- hours
def _clock(now, p):
    p = re.sub(r"نیمه ?شب(?= (?:باشد|باشه|است|بشه))", "ساعت 0", re.sub(r"(?<!از )ظهر(?= (?:باشد|باشه|بشه))", "ساعت 12", p))
    where = places(p)
    vague = bool(_SEVERAL_ZONES.search(p)) and not any("آمریکا" in n for _, _, n in where)
    if _GAP.search(p):
        if vague:
            return UNKNOWN
        two = list(dict.fromkeys((z, n) for _, z, n in where))
        if len(two) == 1 and not re.search(rf"{_B}(?:بین|میان|تا){_E}", p):
            two.append(("", "تهران")) if two[0][0] else None
        if len(two) != 2 or not all(zone(z) for z, _ in two):
            return UNKNOWN
        a, b = (now.astimezone(zone(z)).utcoffset().total_seconds() for z, _ in two)
        if a == b:
            return "time_same", {"a": two[0][1], "b": two[1][1]}, f"{two[0][1]} و {two[1][1]} اختلاف ساعت ندارند."
        first, last = (two[0][1], two[1][1]) if a > b else (two[1][1], two[0][1])
        return "time_gap", {"a": first, "b": last, "t": span(a - b)}, f"{first} {span(a - b)} جلوتر از {last} است."
    until = _UNTIL.search(p)
    if until and (until.group("u") or "") not in ("روز", "هفته") and not _WEEKDAY_CODE.search(p):
        m = re.search(rf"(?:تا|به) (?:(?P<noon>ظهر)|(?P<night>(?:نیمه|نصفه?) ?شب)|(?P<rest>.*))", p)
        at = next((x for x in _HOUR.finditer(p) if re.search(r"(?:تا|به|ساعت) $", p[:x.start()]) or x.group().startswith("ساعت")), None)
        goal = (12, 0) if m and m.group("noon") else (0, 0) if m and m.group("night") or re.search(r"(?:تا|به) .*نیمه شب|نیمه شب", p) else _hour(at) if at else None
        if goal:
            then = now.replace(hour=goal[0], minute=goal[1], second=0, microsecond=0)
            if at and not at.group("part") and then <= now and goal[0] < 12:
                then += timedelta(hours=12)                       # «چقدر مونده به هفت» in the evening means tonight
            then += timedelta(days=then <= now)
            return "time_left", {"t": span((then - now).total_seconds()), "x": f"{then:%H:%M}"}, f"تا {then:%H:%M} به وقت تهران {span((then - now).total_seconds())} مانده است."
        if until.group("u"):
            return UNKNOWN
    known = next((m for m in _HOUR.finditer(p) if m.group().startswith("ساعت") or m.group("part") or m.group("half")), None)
    far = [x for x in where if x[1]]
    if known and (_ASKS_HOUR.search(p) or _CONVERT.search(p) and len(where) > 1) or known and far and re.search(rf"{_B}(?:کی|چه (?:زمانی|موقع)){_E}", p):
        ends = known.start()
        # «ساعت نه صبح در A در B چند است», «اینجا ساعت نه است در B ساعت چند است»: the place next to the hour is where it is that late
        order = where
        if not order:
            return None
        if len(order) == 1 and not order[0][1]:
            return UNKNOWN
        if len(order) == 1:
            pair = (("", "تهران"), order[0][1:]) if order[0][0] > ends and _ASKS_HOUR.search(p[order[0][0]:]) and not re.search(r"^ ?(?:صبح|شب)? ?(?:در|به وقت) (?:منطقه )?", p[known.end():]) else (order[0][1:], ("", "تهران"))
        else:
            pair = order[0][1:], order[1][1:]
        if not all(zone(z) for z, _ in pair):
            return UNKNOWN
        h, minute = _hour(known)
        there = now.astimezone(zone(pair[0][0])).replace(hour=h, minute=minute)
        t = there.astimezone(zone(pair[1][0]))
        return "time_there", {"a": pair[0][1], "b": pair[1][1], "s": f"{there:%H:%M}", "t": f"{t:%H:%M}"}, f"وقتی در {pair[0][1]} ساعت {there:%H:%M} است، در {pair[1][1]} ساعت {t:%H:%M} است."
    if vague and _ASKS_HOUR.search(p):
        return UNKNOWN
    if not where and city_in(p) and city_in(p) not in IRAN and _ASKS_HOUR.search(p):
        return UNKNOWN
    if far and (not _CONVERT.search(p) or re.search("کنونی|فعلی|الان", p)) and not _CHANGE.search(p) and not re.search(rf"{_B}(?:روز|تاریخ|چندم){_E}|w\d", p):
        z, name = far[-1][1:]
        if zone(z):
            return "time_city", {"c": name, "t": f"{now.astimezone(zone(z)):%H:%M}"}, f"ساعت {name} اکنون {now.astimezone(zone(z)):%H:%M} است."
    if _BOTH.search(p):
        return "both", {}, ""
    return UNKNOWN if _CONVERT.search(p) and (far or not where) else None


# ---------------------------------------------------------------- days
_WEEKDAY_CODE = re.compile(r"(?<!\w)w(?P<w>[0-6])(?!\w)")
_WEEKS = re.compile(r"(?:(?P<n>\d+) ?هفته ?(?:ی )?|هفته ?(?:ی )?)(?P<d>دیگه|دیگر|بعد|آینده|قبل|پیش|گذشته)")
_BACK = ("قبل", "پیش", "گذشته")
_MONTH = re.compile(rf"{_B}(?:(?P<this>(?:همین|این) ماه|ماه جاری)|ماه (?P<step>آینده|بعد(?:ی)?|دیگه|قبل|پیش|گذشته)|(?P<m>{'|'.join(MONTHS)})){_E}")
_FEAST = [(re.compile(rf"{_B}(?:{w}){_E}"), day, name) for w, day, name in (
    ("یلدا|شب چله", ("j", 30, 9), "شب یلدا"), ("نوروز|عید نوروز", ("j", 1, 1), "نوروز"), ("سیزده ?ب[ه]? ?در|سیزدهبدر", ("j", 13, 1), "سیزده‌به‌در"), ("(?:پایان|آخر) (?:امسال|سال)|سال (?:نو|جدید)(?! میلادی)", ("j", 1, 1), "نوروز"), ("کریسمس", ("g", 25, 12), "کریسمس"), ("ولنتاین", ("g", 14, 2), "ولنتاین"),
    ("هالووین", ("g", 31, 10), "هالووین"), ("سال نو(?:ی)? میلادی", ("g", 1, 1), "سال نوی میلادی"))]
_GDAY = re.compile(rf"(?<!\w)(?P<d>\d{{1,2}})#? (?P<m>{'|'.join(GREGORIAN)})(?: (?P<y>\d{{4}}))?{_E}")
_NTH_CODE = re.compile(r"(?<!\w)(?P<n>\d{1,2})(?P<k>[#~])")


def _calendar(now, p, jalali, find):
    y, month, today = jalali(now.year, now.month, now.day)

    def shifted(k):
        return (y + (month - 1 + k) // 12, (month - 1 + k) % 12 + 1)

    def first(k_or_month):
        return find(1, k_or_month[1], k_or_month[0])

    def told(day, label):
        a, b, c = jalali(day.year, day.month, day.day)
        w = WEEKDAYS[day.weekday()]
        j = f"{c} {MONTHS[b - 1]} {a}"
        return w, j, f"{day.day} {_GNAMES[day.month - 1]} {day.year}", label

    def say(day, label):
        w, j, g, label = told(day, label)
        claims = [int(m.group("w")) for m in _WEEKDAY_CODE.finditer(p)]
        if claims and "کدام‌روز" not in p and re.search(rf"^(?:و )?(?:آیا|ایا)|یا{_E}|(?:است|هست|ست|هس)$", p) and not re.search(r"چندم|چه (?:روز|تاریخ)", p) and claimed:
            yes = day.weekday() in claims
            return ("day_is" if yes else "day_is_not"), {"l": label, "w": w, "j": j, "g": g}, f"{'بله' if yes else 'نه'}، {label} {w} است ({j})."
        if j.startswith(label):
            return "date_named", {"w": w, "j": j, "g": g}, f"{j} {w} است ({g} میلادی)."
        return "date_other", {"l": label, "w": w, "j": j, "g": g}, f"{label} {w} {j} شمسی ({g} میلادی) است."
    claimed = True

    weekday, nth, m = _WEEKDAY_CODE.search(p), _NTH_CODE.search(p), _MONTH.search(p)
    where = (y, MONTHS.index(m.group("m")) + 1) if m and m.group("m") else shifted((-1 if m.group("step") in _BACK else 1) if m and m.group("step") else 0)
    if where[1] < 1:
        return None
    # ---- feasts and dates of either calendar
    for rx, (kind, d, mon), name in _FEAST:
        if rx.search(p):
            day = find(d, mon, y) if kind == "j" else now.replace(month=mon, day=d)
            if day and day.date() < now.date() and ("امسال" not in p or "مونده" in p or "مانده" in p) and not re.search(r"پارسال|گذشته|بود", p):
                day = find(d, mon, y + 1) if kind == "j" else day.replace(year=day.year + 1)
            return _until_day(now, p, day, name, told) or say(day, name) if day else None
    g = _GDAY.search(p)
    if g:
        try:
            day = now.replace(year=int(g.group("y") or now.year), month=GREGORIAN[g.group("m")], day=int(g.group("d")))
        except ValueError:
            return UNKNOWN
        return _until_day(now, p, day, f"{int(g.group('d'))} {g.group('m')}", told) or say(day, f"{int(g.group('d'))} {g.group('m')}")
    if re.search(rf"{_B}(?:کدام|کدوم){_E}", p) and weekday or weekday and _UNTIL.search(p) and re.search(r"چند ?(?:تا )?w\d", p):
        return UNKNOWN
    if re.search(r"ماه(?: \S+)? چند روزه|(?:آخرین روز|روز آخر) .*ماه", p):
        last = first((where[0] + where[1] // 12, where[1] % 12 + 1)) - timedelta(days=1)
        if "چند روزه" in p:
            n = jalali(last.year, last.month, last.day)[2]
            return "month_long", {"m": MONTHS[where[1] - 1], "n": n}, f"{MONTHS[where[1] - 1]} {n} روز دارد."
        return say(last, f"آخر {MONTHS[where[1] - 1]}")
    if re.search(r"چند (?:تا )?w\d", p) and weekday and (m or "ماه" in p):
        start = first(where)
        days = [start + timedelta(days=i) for i in range(31) if jalali(*(start + timedelta(days=i)).timetuple()[:3])[1] == where[1]]
        n = sum(d.weekday() == int(weekday.group("w")) for d in days)
        return "month_has", {"m": MONTHS[where[1] - 1], "w": WEEKDAYS[int(weekday.group("w"))], "n": n}, f"{MONTHS[where[1] - 1]} {n} {WEEKDAYS[int(weekday.group('w'))]} دارد."
    # ---- «دومین شنبه‌ی ماه آینده», «جمعه سوم این ماه»
    turn = weekday and next((x for x in _NTH_CODE.finditer(p) if x.group("k") == "~" and re.match(r" w\d", p[x.end():]) or m and p[:x.start()].endswith(weekday.group() + " ") and int(x.group("n")) <= 5 and not m.group("m")), None)
    if turn or weekday and re.search(r"آخرین w\d", p):
        start = first(where)
        days = [d for d in (start + timedelta(days=i) for i in range(31)) if jalali(d.year, d.month, d.day)[1] == where[1] and d.weekday() == int(weekday.group("w"))]
        n = int(turn.group("n")) if turn else 0
        if n > len(days):
            return UNKNOWN
        day, others = days[n - 1], [x for x in _NTH_CODE.finditer(p) if x.group("k") == "#" and x is not turn and (not turn or x.start() != turn.start())]
        label = f"{'آخرین' if not turn else _TURNS[n]} {WEEKDAYS[day.weekday()]} {MONTHS[where[1] - 1]}"
        if others:
            yes = jalali(day.year, day.month, day.day)[2] == int(others[0].group("n"))
            w, j, gg, _ = told(day, label)
            return ("day_is" if yes else "day_is_not"), {"l": label, "w": w, "j": j, "g": gg}, f"{'بله' if yes else 'نه'}، {label} {j} است."
        claimed = False
        return say(day, label)
    if re.search(r"1~ روز|روز 1#", p) and m:
        return say(first(where), f"اول {MONTHS[where[1] - 1]}")
    # ---- a weekday some weeks away
    weeks = _WEEKS.search(p)
    if weekday and weeks and not nth:
        n = int(weeks.group("n") or 1) * (-1 if weeks.group("d") in _BACK else 1)
        monday = now - timedelta(days=(now.weekday() - 5) % 7)     # the Persian week begins on Saturday
        day = monday + timedelta(days=7 * n + (int(weekday.group("w")) - 5) % 7)
        claimed = False
        return say(day, f"{WEEKDAYS[day.weekday()]} {weeks.group()}")
    if weekday and not nth and re.search(rf"w\d ?(?:ی )?(?:{'|'.join(_BACK)}){_E}", p):
        claimed = False
        day = now - timedelta(days=(now.weekday() - int(weekday.group("w"))) % 7 or 7)
        return say(day, f"{WEEKDAYS[day.weekday()]} گذشته")
    # ---- a day of a month: «بیست و پنجم چند شنبه است», «امروز ششم فروردینه؟», «چند روز تا چهارم خرداد مونده»
    named = m and m.group("m") and re.search(rf"(?<!\w)(?P<n>\d{{1,2}})#? (?:ی )?{m.group('m')}{_E}", p)
    if named or nth and nth.group("k") == "#" and int(nth.group("n")) <= 31:
        n = int((named or nth).group("n"))
        if not named and not _AT_START.match(p[:nth.start()]):
            return None
        if not named and not re.search(r"کدام‌روز|چه روز|روزی|w\d|تاریخ|ماه|امروز|آخر هفته", p):
            return None
        year = re.search(r"(?<!\w)(1[34]\d\d)(?!\w)", p)
        step = 1 if re.search(r"سال (?:بعد|دیگه|آینده)", p) else -1 if re.search(r"پارسال|سال (?:قبل|پیش|گذشته)", p) else 0
        day = find(n, where[1], int(year.group(1)) if year else where[0] + step)
        if day is None:
            return UNKNOWN
        label = f"{n} {MONTHS[where[1] - 1]}"
        if re.search(rf"امروز{_E}", p) and not re.search(r"کدام‌روز|چه روز|چندم", p):
            w, j, gg, _ = told(now, "")
            yes = day.date() == now.date()
            return ("today_is" if yes else "today_is_not"), {"w": w, "j": j, "g": gg}, f"{'بله' if yes else 'نه'}، امروز {w} {j} است."
        if "آخر هفته" in p:
            w, j, gg, _ = told(day, label)
            yes = day.weekday() in (3, 4)
            return ("day_is" if yes else "day_is_not"), {"l": label, "w": w, "j": j, "g": gg}, f"{'بله' if yes else 'نه'}، {label} {w} است."
        back = _until_day(now, p, day if day.date() >= now.date() else find(n, where[1], y + 1), label, told)
        return back or say(day, label)
    return None


_TURNS = ["", "اولین", "دومین", "سومین", "چهارمین", "پنجمین"]
_GNAMES = ["ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر"]


def _until_day(now, p, day, label, told):
    m = _UNTIL.search(p)
    if not m or day is None or m.group("u") not in ("روز", "هفته", None):
        return None
    w, j, g, _ = told(day, label)
    n = (day.date() - now.date()).days
    return "days_left", {"l": label, "n": n, "w": w, "j": j, "g": g}, f"تا {label} {n} روز مانده است ({w}، {j})."
