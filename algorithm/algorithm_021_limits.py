# -*- coding: utf-8 -*-
"""Algorithm(21): کارهایی که ربات نمی‌تواند بکند (آلارم، چراغ، سفارش، ایمیل)؛ صادقانه می‌گوید، نه جستجوی وب"""
import re

from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L

# «چراغو خاموش کن», «درو ببند»: an order to do something to a thing outside the chat
_ORDER = re.compile(rf"^(?:(?:لطفا|بی ?زحمت|یه لحظه|پاشو|برو) )?(?P<thing>[{L}]{{2,}}?)(?:و| (?:رو|را)) (?:(?:برام|واسم|زود|زودتر) )?(?:(?:خاموش|روشن|باز|پیدا|تمیز|جمع|وصل|شارژ|خالی|پر) کن|ببند|بخر|بیار|بفرست|بشور)(?![{L}])")
# what a sentence wants is said by its last verb: «در مورد آب و هوا به عمویم ایمیل بفرست» wants no weather, «آهنگ فیلم ... رو پخش کن» no film
_LAST_VERB = re.compile(rf"(?<![{L}])(?:(?:پخش|پلی|یادآوری|بیدار|روشن|خاموش|رزرو|دانلود|ذخیره|آلارم|زنگ|تماس|ایمیل|پیامک|اس ?ام ?اس|تاکسی|اسنپ|بلیط?|بلیت) ?(?:رو |را |و )?(?:کن(?:ید|ین|ی)?|بزن(?:ید|ین|ی)?|بفرست(?:ید|ین|ی)?|بگیر(?:ید|ین|ی)?|ش کن|بذار|بخر)|"
                        rf"(?:بنداز|تنظیم کن|کوک کن)(?:ید|ین|ی)?)(?: لطفا| برام| دیگه| الان)?$")
# the calendar, mail and alarms of the speaker: only their phone knows (what they told here is found by the memory first)
_THEIR_PHONE = re.compile(rf"(?<![{L}])(?:ایمیل|پیامک|آلارم|یادآور|زنگ هشدار|تقویم|قرار|جلسه|مخاطب|تماس|لیست خرید)(?:ها|های|ی|ا)?(?:م|ام|یم)(?![{L}])|(?<![{L}])(?:ایمیل|پیامک|آلارم|یادآور|تقویم|قرار|جلسه|مخاطب|تماس)(?:ها|های|ی|ا|هایی)? (?:[{L}]+ ){{0,3}}(?:من|برای من|برام|واسم)(?![{L}])|"
                          rf"(?<![{L}])(?:قرار|جلسه|تماس|ایمیل|آلارم)(?:ها|های)? [{L}]{{3,}}م(?![{L}])")
_QUOTED = re.compile(rf"(?<![{L}])(?:می ?)?(?:گفت|گفتن|گفتم|میگه|میگن|گفته)(?![{L}])")
_TOLD = re.compile(rf"(?<![{L}])(?:ن?می[{L}]{{1,}}(?:م|یم|ه|ن)|[{L}]+(?:دم|تم|دیم|تیم|دن|تن)|دارم|داریم|داره|بود|شد|[{L}]{{2,}}(?:مه|شه|حه|ته|ره|ده|نه))$|(?<![{L}])ن?می[{L}]{{1,}}(?:م|یم)(?![{L}])")
# «می‌خوام رادیو گوش بدم», «لطفا ... خبرشان بده»: an order after all; «می‌خوام برم شمال» is a plan
_WISHES = re.compile(rf"(?<![{L}])(?:(?:می ?)?خوا(?:م|هم|یم|هیم)|نیاز|لازم|لطفا|بیا|یادآوری|دوست دارم (?:به |رادیو ))(?![{L}])(?!.*(?<![{L}])(?:برم|بروم|بریم|می ?رم|باشم|بشم)(?![{L}]))")
_IN_CHAT = {"پروژه", "سوال", "جواب", "اسمم", "حرف", "نظرت", "کد", "معنی", "اینا"}


class Limits(BaseAlgorithm):
    number = 21
    name = "limits"
    intent = "device"
    description = "گفتنِ صریحِ محدودیت‌ها برای دستورهای بیرون از گفتگو"
    priority = 4
    ceiling = 0.915

    def match(self, ctx):
        if "چطور" not in ctx.plain and "چجور" not in ctx.plain and "چگونه" not in ctx.plain:
            if _LAST_VERB.search(ctx.plain) and len(ctx.plain.split()) > 1 and not _QUOTED.search(ctx.plain):
                return 0.915
            if _THEIR_PHONE.search(ctx.plain) and ctx.kind == "question":
                return 0.915
        m = _ORDER.match(ctx.plain)
        return 0.8 if m and m.group("thing") not in _IN_CHAT else 0.0

    def accepts(self, ctx):
        if ctx.kind == "statement" and _TOLD.search(ctx.plain) and not _LAST_VERB.search(ctx.plain) and not (_WISHES.search(ctx.plain) and ctx.evidence.p >= 0.86):
            return False                                         # «پنجشنبه با سارا میرم کوه» is news, no order
        return ctx.kind in ("request", "statement", "question") and ctx.evidence.p >= 0.5

    def run(self, ctx):
        return Result(ctx.say("limits", "این کار از من برنمی‌آید؛ فقط می‌توانم در همین گفتگو جواب بدهم."), 0.6, data={"key": "limits"})
