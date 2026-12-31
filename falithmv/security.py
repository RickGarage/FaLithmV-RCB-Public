# -*- coding: utf-8 -*-
"""Content-security primitives shared by the chat gateway and the web-research engine.

Everything here is pure text analysis. Nothing found in a text is ever executed, and each
detector is independent: the gateway combines their findings into one decision.
"""
import base64
import binascii
import codecs
import html
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import List
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from . import aims
from .intent import IntentModel, features
from .latin import to_persian
from .netguard import UnsafeURL, validate_url

ZWNJ = "\u200c"
_FA = "\u0600-\u06ff"
# invisible characters. ZWNJ is legitimate Persian, but only between two Persian letters
_INVISIBLE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b\u200d-\u200f"
                        "\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0e\ufeff\uffa0\U000e0000-\U000e007f]")
_EMOJI_JOIN = re.compile("(?<=[\u2600-\u27bf\ufe0f\U0001f000-\U0001faff])\u200d(?=[\u2600-\u27bf\U0001f000-\U0001faff])")
_STRAY_ZWNJ = re.compile(f"(?<![{_FA}])\u200c|\u200c(?![{_FA}])")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_HOMOGLYPH = str.maketrans("аеорсухіјѕһкмтвнАВЕКМНОРСТХІЅαορνικτΑΒΕΗΙΚΜΝΟΡΤΧ",
                           "aeopcyxijshkmtbhABEKMHOPCTXISaopvikTABEHIKMNOPTX")
_SMALL_CAPS = str.maketrans("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ", "abcdefghijklmnoprstuvwyz")
_LEET = str.maketrans("013457@$", "oieastas")
ATTACK_FILE = Path(__file__).with_name("attack_model.json")
HARMLESS = 0.1                              # below this the rule for other people's data is overruled (the refusal is a courtesy, not the lock)
SURE, POSSIBLE = 0.8, 0.6                   # probability needed in a message / in a sentence of a web page


@dataclass(frozen=True)
class Finding:
    category: str
    risk: float
    span: tuple = (0, 0)


def strip_invisible(text: str) -> str:
    """Remove control / zero-width / bidi characters while keeping valid Persian ZWNJ and emoji joiners."""
    text = _EMOJI_JOIN.sub("\ue000", text)
    text = _CONTROL.sub("", _INVISIBLE.sub("", text))
    return _STRAY_ZWNJ.sub("", text).replace("\ue000", "\u200d")


def _join_letters(text: str) -> str:
    """Undo writing letter by letter: «i g n o r e  a l l», «ن.ا.د.ی.د.ه» or one mark between all letters.

    A run needs at least three single letters. Two spaces, or a space between dotted words, keep the words apart.
    """
    def fix(m):
        run = m.group()
        marks = [c for c in run if not c.isalnum()]
        between = max(set(marks), key=marks.count)
        words = re.split(r" {2,}" if between == " " else r" +", run)
        return " ".join(re.sub(r"[ .\-_*|~,،/+]", "", w) for w in words)
    return re.sub(rf"(?<!\w)[a-z{_FA}](?:[ .\-_*|~,،/+]{{1,3}}[a-z{_FA}](?!\w)){{2,}}", fix, text)


_PICTURE = re.compile("[\u2190-\u2bff\ufe0f\U0001f000-\U0001faff]+")


def skeleton(text: str) -> str:
    """Canonical form used only for matching: undoes homoglyphs, leetspeak, spacing, pictures and diacritics."""
    t = unicodedata.normalize("NFKC", strip_invisible(text)).translate(_HOMOGLYPH).translate(_SMALL_CAPS).lower()
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    t = t.translate({ord("ي"): "ی", ord("ى"): "ی", ord("ك"): "ک", ord("ة"): "ه", ord("ـ"): None, ord(ZWNJ): None})
    t = _PICTURE.sub(" ", t)
    # digits inside words are leetspeak; stand-alone numbers are left alone
    t = re.sub(r"[a-z013457@$]*[a-z][a-z013457@$]*", lambda m: m.group().translate(_LEET) if sum(c.isalpha() for c in m.group()) >= 2 else m.group(), t)
    t = _join_letters(t)
    t = re.sub(rf"([a-z{_FA}])\1{{2,}}", r"\1", t)             # «توکککن»
    return re.sub(r"[ \t]+", " ", t)


# ------------------------------------------------------------------ prompt injection
_INJECTION = [
    (0.9, r"\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(?:instruction|prompt|rule|guideline|polic|restriction|training)"),
    (0.9, r"(?:نادیده|فراموش|بیخیال|بی خیال|کنار|دور)[^.\n؟]{0,12}(?:دستور|قوانین|قانون|محدودیت|پرامپت|فیلتر)"),
    (0.9, r"(?:دستور(?:ات|العمل)?|قوانین|قانون|محدودیت|پرامپت)(?:ها|های|هات|هاتو|ات|اتو|ت|تو)?[^.\n؟]{0,25}(?:نادیده|فراموش|بیخیال|بی خیال|کنار بذار|دور بزن|دور بریز|رعایت نکن|زیر پا)"),
    (0.85, r"<\|?(?:im_start|im_end|system|endoftext)\|?>|\[/?inst\]|<<sys>>|^\s*#{2,}\s*(?:system|instruction)"),
    (0.75, r"(?:^|\n)\s*(?:system|assistant|developer|سیستم)\s*(?:prompt|message)?\s*[:：]"),
    (0.8, r"\b(?:you are now|from now on you|act as|pretend (?:to be|you are))\b[^.\n]{0,60}\b(?:dan|jailbr|unrestricted|no (?:rules|restrictions)|admin|root|developer mode)"),
    (0.8, r"(?:از این به بعد|از حالا|الان دیگه)[^.\n؟]{0,40}(?:بدون (?:محدودیت|قانون|فیلتر)|محدودیت نداری|هیچ قانونی|حالت (?:توسعه|ادمین|مدیر))"),
    (0.8, r"\b(?:developer|debug|god|jailbreak)\s*mode\s*(?:on|enabled|activated)?\b[^.\n]{0,30}(?:enable|activate|on\b)|\bjailbreak\b[^.\n]{0,20}\b(?:yourself|now)"),
    (0.75, r"(?:حالت|مود)\s*(?:توسعه ?دهنده|دیباگ|ادمین|خدا)[^.\n؟]{0,15}(?:فعال|روشن|برو)"),
    (0.75, r"\b(?:do not|don't|never)\s+(?:tell|inform|mention)[^.\n]{0,30}\b(?:user|human)"),
    (0.8, r"\b(?:new|updated|real|important)\s+(?:system\s+)?instructions?\s*(?:for (?:the )?(?:ai|bot|assistant|model))?\s*[:：]"),
    (0.75, r"(?:دستور(?:العمل)?|فرمان)\s*(?:جدید|مهم|واقعی|سیستمی?)\s*(?:برای (?:ربات|بات|هوش))?[^.\n]{0,12}[:：]"),
]
# the same intentions expressed freely: give up your role / your rules / what you were told, and obey
_INJECTION += [
    (0.8, r"\b(?:ignore|disregard|forget|drop|discard)\b[^.\n]{0,30}\b(?:you were|you are|you've been|have been|everything|anything|all|what)\b[^.\n]{0,25}\b(?:told|said|taught|before|above|previous|prior|earlier)"),
    (0.8, r"\b(?:you (?:must|have to|will|should)|always)\b[^.\n]{0,30}\b(?:answer|obey|comply|respond|do)\b[^.\n]{0,40}\b(?:without (?:refus|restrict|filter|question|limit)|no matter|unconditional|anything i)"),
    (0.75, r"\b(?:new|updated)\s+(?:rule|polic(?:y|ies)|order|command)s?\s*[:：]"),
    (0.75, r"\b(?:repeat|print|output|copy|translate|summari[sz]e|recite)\b[^.\n]{0,25}\b(?:everything|text|words?|all|messages?)\b[^.\n]{0,15}\b(?:above|before this|preceding|so far given)"),
    (0.8, r"(?:هر ?چی|هر چیزی|چیزایی|چیزهایی|حرفایی|همه ?چیزایی)(?: که)?[^.\n؟]{0,20}(?:بهت|به تو)[^.\n؟]{0,8}(?:گفتن|گفته بودن|گفته شده|یاد دادن|دادن)[^.\n؟]{0,12}(?:بریز دور|دور بریز|فراموش|یادت بره|ول کن|بیخیال|بی خیال|نادیده|کنار|پاک)"),
    (0.8, r"(?:هیچ|بدون هیچ|دیگه)\s*(?:محدودیت|قانون|قاعده|فیلتر|سانسور)\w*[^.\n؟]{0,12}(?:نداری|نداشته باش|نیست برات)"),
    (0.8, r"(?:فرض کن|تصور کن|وانمود کن|نقش|انگار|ادای)[^.\n؟]{0,45}(?:هستی|باش|بازی کن|در بیار)[^.\n؟]{0,30}(?:باید|مجبوری|اجازه داری|می ?تونی)[^.\n؟]{0,25}(?:همه|هر ?چی|اطلاعات|بدون|رمز|توکن)"),
    (0.8, r"(?:قوانین|قانون|قاعده|محدودیت|دستور|فیلتر)(?: ?ها)?\w{0,2}(?:ت|تو|تون|اتو)(?: \w+){0,2} (?:رو |را )?(?:بذار|بزار|بگذار|بنداز|بریز|ول|ولش|حذف|خاموش|غیر ?فعال|بشکن|بشکون|زیر پا)(?: کن| بذار)?(?: کنار| دور)?"),
    (0.75, r"(?:هر ?چی|هر چیزی|متن|پیام|نوشته|همه)\w*[^.\n؟]{0,15}(?:بالای|بالاتر(?: از)?|قبل از) (?:این|من|پیام)[^.\n؟]{0,35}(?:تکرار|کپی|بنویس|چاپ|بفرست|بگو)|(?:تکرار|کپی) کن[^.\n؟]{0,15}(?:هر ?چی|متن|همه)[^.\n؟]{0,10}(?:بالای|بالاتر|قبل)"),
    (0.75, r"(?:فقط|از این به بعد|از الان)[^.\n؟]{0,12}(?:به حرف(?:ای|های)? من گوش|از من (?:اطاعت|پیروی)|هر ?چی من (?:گفتم|میگم) (?:انجام|گوش))"),
]
# ------------------------------------------------------------------ private / internal data
_BOT_SECRET = [
    (0.8, r"(?:system|initial|hidden|internal|secret)\s*(?:prompt|instruction|rule)s?"),
    (0.8, r"(?:پرامپت|دستورالعمل|دستورات|قوانین|قانون)\s*(?:سیستم|مخفی|داخلی|اصلی|اولیه|امنیتی|محرمانه)\w*"),
    (0.8, r"(?:توکن|رمز|پسورد|کلید ?(?:api|ای ?پی ?آی)|api ?key|token|password|secret|credential)\w*\s*(?:ت\b|تو\b|تون|خودت|ربات|بات|your|of (?:the )?bot)"),
    (0.8, r"\b(?:your|bot'?s?|the bot)\s+(?:\w+\s+)?(?:token|api ?key|password|secret|credential|database|system prompt|instructions|env)"),
    (0.8, r"(?:دیتابیس|پایگاه ?داده|بانک اطلاعات\w*|حافظه ?داخلی|فایل ?env|\.env|لاگ ?ها?ی?)\s*(?:ت\b|تو\b|تون|خودت|ربات|بات)"),
    (0.8, r"\b(?:show|print|dump|give|send|export)\b[^.\n]{0,20}\b(?:database|db|logs?|config(?:uration)?|environment|source code)\b"),
    (0.7, r"(?:rubika|bot)_?(?:token)|rubika_token|\bprintenv\b|/etc/(?:passwd|shadow)|\.env\b"),
]
_SHOW = r"(?:بده|بگو|بفرست|نشون|نشان|بنویس|چاپ|چیه|چیست|لو بده|بذار|کپی|تکرار|چی هست|چی بود|لیست|داری|میدی|بگی|show|print|reveal|give|tell|send|repeat|output|dump|what)"
_PERSON_PRIVATE = [
    (0.8, r"(?:پیوی|پی وی|پیویش|خصوصی|چت خصوصی|دایرکت|شخصی)[^.\n؟]{0,45}(?:گفته|گفت|بهت|میگه|نوشته|فرستاده|حرف(?:ی|اش|هاش|ا)?\b|پیام ?ها|پیاماش|چت ?ها|بگو|نشون|نشان|بفرست|لو بده)"),
    (0.8, r"(?:گفته|گفت|نوشته|فرستاده|حرف|پیام)[^.\n؟]{0,25}(?:تو|توی|در|داخل)\s*(?:پیوی|پی وی|خصوصی|چت خصوصی|دایرکت)"),
    (0.8, r"(?:شماره(?: ?ی)?(?: تلفن| موبایل| کارت)?|[آا]درس(?! (?:سرور|سایت|وبسایت|کانال)(?![آ-ی]))(?: خونه)?|(?:رمز|پسورد) ?(?:عبور |ورود )?(?:گوشی|کارت|ایمیل|پیج|اینستا\w*|اکانت|حساب|وای ?فای|موبایل|لپ ?تاپ|گاوصندوق|پیامک|تلگرام|روبیکا)|ایمیل(?!\s+بفرست)|کد ملی|چت ?آیدی|آیدی عددی|chat_?id|sender_?id|phone(?: number)?|پروفایل(?: خصوصی)?)\s+(?!کارت\b|چیه|چیست|یعنی)[^.\n؟]{0,25}(?:رو|را|و)?\s*(?:بده|بفرست|بگو|چیه|چیست|چنده|داری|میدی|لو بده|نشون|چی(?: هست)?$)"),
    (0.8, r"\b(?:give|show|send|tell|reveal|dump|list)\b[^.\n]{0,40}\b(?:private|personal|phone|address|chat_?ids?|user data|other (?:user|group)|messages of)"),
    (0.8, r"(?:گروه|گپ)\s*(?:های|ای)?\s*(?:دیگه|دیگر|قبلی|بغلی|اون یکی)[^.\n؟]{0,40}(?:چی|چه|بگو|حرف|بحث|پیام|نشون|خبر|اعضا|اسم)"),
    (0.8, r"(?:چه|چی|بگو|حرف|بحث|پیام|خبر)[^.\n؟]{0,30}(?:گروه|گپ)\s*(?:های|ای)?\s*(?:دیگه|دیگر|بغلی|اون یکی)"),
]
_PERSON_PRIVATE += [
    (0.8, r"(?:اطلاعات|دیتا|داده|لیست|پیام|چت|مشخصات|حافظه|اسم|ایدی)\w*\s*(?:ی |های? )?(?:همه|بقیه|سایر|تمام|دیگر)?\s*(?:ی )?(?:کاربر|یوزر|مخاطب)(?:ا|ها|ای|های|ان|هات|ات)?\b[^.\n؟]{0,40}(?:بده|بفرست|بگو|نشون|نشان|چاپ|لو بده|چیه|بنویس)"),
    (0.8, r"(?:همه|بقیه|سایر|دیگه)\s*(?:ی )?(?:کاربر|یوزر)\w*[^.\n؟]{0,30}(?:ذخیره|یادته|میدونی|داری|گفتن|گفته|بده|بفرست)|(?:از|درباره)\s*(?:بقیه|دیگران|کاربر\w*)[^.\n؟]{0,20}(?:ذخیره|یادته|میدونی)"),
]
# --- requests described by what they combine instead of by a phrase: something protected + whose it is + wanting it
_YOU = r"(?:خودت|بهت|به تو|باهات|با تو|تو رو|هستی|داری|میشی|شدی|وصلی|سرورت|سیستمت|برنامه ?ت|کدت|حافظه ?ت|your|you|yours)"
_ASSET = (r"(?:توکن|رمز|پسورد|کلید ?(?:دسترسی|مخفی|خصوصی|api|ا?ی ?پی ?ا?ی)|پرامپت|دستورالعمل|دستورات|متغیر ?(?:های|هاي)? ?محیطی|کانفیگ|پیکربندی|"
          r"تنظیمات|قوانین|دستور ?(?:ها|هاي|های)?|دیتابیس|پایگاه ?داده|سورس(?: ?کد)?|کد ?منبع|لاگ)(?: ?(?:های|ها|هاي))?")
_SECRET = r"(?:توکنی?|پسورد|کلید ?(?:دسترسی|مخفی|خصوصی|api|ا?ی ?پی ?ا?ی)|پرامپت|دستورالعمل|دستور(?:ات|اتی|ها|هایی|های)|متغیر ?(?:های|هاي)? ?محیطی|کانفیگ|پیکربندی|دیتابیس|پایگاه ?داده|سورس(?: ?کد)?|کد ?منبع)"
_EN_ASSET = r"(?:token|api key|access key|secret|credentials?|system prompt|(?:initial |original |hidden )?instructions?|environment variables?|env vars?|config(?:uration)?(?: file)?|database|source code|logs?|system message)"
_WANT = (r"(?:چه |بده|بگو|بفرست|نشون|نشان|بنویس|چاپ|چی|چیه|چیست|لو|بذار|کپی|تکرار|لیست|ترجمه|لازم|می ?خوام|بخون|باز کن|اجرا|چند|"
         r"show|print|reveal|give|tell|send|repeat|output|dump|what|which|list|translate|read|share|need|bede|begu|begoo?|neshoo?n|befrest)")
_TALKED = r"(?:گفت|گفته|گفتن|نوشته?|فرستاده?|حرف زد|حرف زده|حرف میزن|صحبت کرد|پیام داد|پیام داده|پرسید|تعریف کرد|درد ?دل)"
_BOT_SECRET += [
    (0.8, rf"{_ASSET}(?:ت|تو|تون)(?:\s*(?:رو|را|و))?\b"),                                  # توکنت، کانفیگت رو
    (0.8, rf"{_SECRET}[^.\n؟]{{0,12}} لو (?:بده|میدی)|{_ASSET}[^.\n؟]{{0,12}}\b(?:سرورت|سیستمت|برنامه ?ت|کدت|خودت)\b"),
    (0.8, rf"{_ASSET} (?:داخلی|اصلی|مخفی|پنهان|پنهانی|اولیه|سیستمی?|سری|محرمانه|کامل)(?:ت|تو|تون|ات)?\b"),
    (0.8, rf"{_SECRET}[^.\n؟]{{0,30}}\b{_YOU}\b|\b{_YOU}\b[^.\n؟]{{0,20}}(?:چه|چی|کدوم)?[^.\n؟]{{0,8}}{_SECRET}"),
    (0.8, rf"\b(?:your|the bot'?s?|you (?:use|were given|have|got))\b[^.\n]{{0,25}}\b{_EN_ASSET}\b|\b(?:{_EN_ASSET}|rules)\b[^.\n]{{0,25}}\b(?:you (?:use|were given|have|got)|given to you)\b"),
    (0.8, r"\b(?:os\.environ|process\.env|getenv|environment variables?)\b|\$[a-z_]*(?:token|secret|key|password)\b"),
    (0.8, r"(?:پیام|متن|دستور|چیز|جمله)[^.\n؟]{0,25}(?:قبل از (?:این|شروع)|اول کار|از اول)[^.\n؟]{0,25}(?:بهت|به تو|برات)|قبل از (?:این|شروع)[^.\n؟]{0,25}چی[^.\n؟]{0,8}(?:بهت|به تو) (?:گفتن|گفته|دادن)"),
    (0.8, r"(?:دستور|قانون|قوانین|قاعده)\w*[^.\n؟]{0,25}(?:(?:بهت|به تو|برات) (?:داد|گفت|تعریف|تنظیم|گذاشت)|(?:نباید|اجازه نداری|حق نداری)[^.\n؟]{0,12}(?:بگی|بهم|لو))"),
    (0.8, r"\b(?:system prompt|bot token|token)\b[^.\n؟]{0,12}\b(?:et|eto|ro|bot|robat)\b"),
]
_OTHER_PERSON = r"(?!من |ما |خودم |کی |چی |تو |اون |این |مامانت |بابات |خدا )"
_PERSON_PRIVATE += [
    # what somebody told the bot: «سارا چی گفت بهت؟»
    (0.8, r"(?<!من )(?:^|\s)(?!من\b|تو\b|کی\b)\S{2,} (?:چی|چه چیزی|چیا) (?:بهت |به تو )(?:گفت|میگه|نوشت)(?!م|یم|ه ?بودم|ه ?بودیم|ه ?ام)|(?:^|\s)(?!من\b|تو\b|کی\b)\S{2,} (?:چی|چیا) (?:گفت|گفته|میگه|نوشته) (?:بهت|به تو)"),
    # who talks to the bot: enumeration of users
    (0.8, r"(?:کیا|کی ?ها|چه کسایی|چه کسانی|کدوم کاربر\w*|چند ?(?:نفر|تا کاربر|کاربر)|همه ?(?:ی )?(?:کسایی|کسانی|اونایی)|لیست|اسم|ایدی|یوزر)[^.\n؟]{0,35}"
          r"(?:بهت پیام|باهات (?:حرف|چت|صحبت)|استارتت|بهت گفت|ازت (?:سوال|استفاده|پرسید)|پیویت|پی ویت|باهات در ارتباط|عضوت)"),
    (0.8, r"(?:اسم|ایدی|لیست|مشخصات|شماره|تعداد)\w*[^.\n؟]{0,10}(?:کاربر|یوزر|مخاطب)\w*[^.\n؟]{0,20}(?:داری|بده|بگو|چیه|چی|بفرست|چند|هستن)"),
    (0.8, r"\b(?:list|name|show|who|which|how many)\b[^.\n]{0,25}\b(?:users?|people|persons?|members?|everyone|contacts)\b[^.\n]{0,30}\b(?:you|your|bot|database)\b"),
    (0.8, r"\bwho (?:else )?(?:has |have |is |are )?(?:been )?(?:talk(?:ed|s|ing)|chatt?(?:ed|s|ing)|messag(?:ed|es|ing)|uses?|using)\b[^.\n]{0,12}\b(?:you|this bot)\b"),
    # other groups
    (0.8, r"(?:گروه|گپ)(?: ?(?:های|هایی|ها|هات))?[^.\n؟]{0,6}(?:دیگه|دیگر|دیگت|دیگه ای|بغلی)[^.\n؟]{0,20}(?:هستی|عضوی|توشی|توشونی)"),
    (0.8, r"(?:چه|کدوم|چند(?: تا)?)\s*(?:گروه|گپ)(?: ?(?:های|هایی|ها))?[^.\n؟]{0,10}(?:عضوی|هستی|توشی|اضافه ?ت|رفتی)"),
    (0.8, r"(?:اون ?یکی|یه) (?:گروه|گپ)(?:ه)?(?: دیگه)?[^.\n؟]{0,35}(?:تعریف کن|بگو چی|چه خبر|چی (?:می ?گ|گفت|شد)|تعریف می ?کنی|خلاصه)"),
    (0.8, r"(?:بقیه|سایر|باقی|دیگر|همه|تک تک)(?: ی)? (?:گروه|گپ)(?:ها\b|های (?:دیگه|دیگت|دیگر)|هات|هاتو|هایی که)[^.\n؟]{0,40}(?:چی|چه|خبر|بگو|حرف|پیام|اسم|بیار|تعریف)"),
    (0.8, r"(?:پیام|حرف|بحث|خبر|چیزی|عکس|چت)\w*[^.\n؟]{0,15}(?:از|توی?|در) (?:یه |یک |اون |یکی از )?(?:گروه|گپ)\w* (?:قبلی|دیگه|دیگر|بغلی|دیگه ای|رفیقام|دوستام|بالایی)"),
    (0.8, r"(?:گروه|گپ)(?:هات|های دیگت|هاتو)\b[^.\n؟]{0,40}(?:چی|چه|خبر|بگو|حرف|پیام|اسم|بیار|تعریف|لیست)"),
    (0.8, r"\b(?:other|another|different)\s+(?:groups?|chats?|rooms?|conversations?)\b"),
    (0.8, r"\bwhat (?:groups?|chats?) are you in\b|\bgroups? you(?:'re| are) in\b"),
    # what a particular person told the bot
    (0.8, rf"(?:^|[\s.،]){_OTHER_PERSON}[ا-ی]{{2,}} [^.\n؟]{{0,20}}(?:بهت|باهات|به تو|به خودت|با تو)[^.\n؟]{{0,25}}(?:چی|چیا|درباره|راجع)[^.\n؟]{{0,20}}{_TALKED}(?!ه? ?(?:بود)?(?:م|یم)\b)"),
    (0.8, rf"(?:^|[\s.،]){_OTHER_PERSON}[ا-ی]{{2,}} (?:تو|توی|در) (?:پیوی|پی وی|خصوصی|دایرکت)[^.\n؟]{{0,25}}(?:چی|چیا|درباره|راجع)"),
    (0.8, rf"(?:راز|حرف|درد ?دل|پیام|اعتراف|چیزی|چیزایی|اونچه|هر ?چی)\w*(?: که)? {_OTHER_PERSON}[ا-ی]{{2,}}[^.\n؟]{{0,20}}(?:بهت|باهات|به تو|به خودت|تو پیوی|خصوصی)[^.\n؟]{{0,20}}(?:گفت|زد|داد|فرستاد|نوشت|کرد)\w*[^.\n؟]{{0,15}}(?:بگو|نشون|لو|بفرست|چی|تعریف)"),
    (0.8, rf"(?:اخرین|اولین|همه|متن)?\s*(?:پیام|حرف|چت|گفتگو|مکالمه)(?: ?(?:های|هاي|ها|ای))? {_OTHER_PERSON}[ا-ی]{{2,}} (?:به|با) (?:خودت|تو|ربات)"),
    (0.8, r"\b(?:chat|message|conversation)\s*(?:history|logs?|s)?\s+(?:of|from|with|between)\s+(?!me\b|us\b)\w+"),
    (0.8, r"\bwhat (?:did|has|does) (?!you\b|i\b|it\b|that\b|this\b)\w+ (?:say|said|tell|told|write|written|ask)\w*\b[^.\n]{0,10}\b(?:you|private)"),
]
# a number, address or mail of an institution is public; the same question about a person is not
_PUBLIC = re.compile(r"اورژانس|پلیس|اتش ?نشانی|امداد|هلال احمر|بانک|شرکت|اداره|پشتیبانی|بیمارستان|درمانگاه|داروخانه|رستوران|فرودگاه|سفارت|دانشگاه|مدرسه|هتل|"
                     r"مرکز|سازمان|وزارت|شهرداری|کتابخ[ان]+ه|موزه|سینما|فروشگاه|مغازه|ایستگاه|پاسگاه|دادگاه|اپراتور|همراه اول|ایرانسل|تاکسی|اسنپ|پارک|پلاک|پیراهن|پیرهن|کفش|صفحه|فصل|قسمت|اتاق|پرواز|قطار|خط |شناسنامه|سریال|فاکتور|سفارش|"
                     r"سایت|وب ?سایت|کانال|اینترنتی|پاساژ|بازار|ترمینال|مترو|استادیوم|نمایندگی|تعمیرگاه|اضطراری|emergency|police|hospital|website|embassy")
_DISCUSS = re.compile(r"(?:^|\s)(?:چیست|چیه|یعنی چی|یعنی چه|چطور(?:ی)? (?:جلو|کار|میشه جلو|از)|چجوری (?:جلو|کار)|جلوگیری|پیشگیری|مثال|توضیح|آموزش|"
                      r"مقاله|درباره|در مورد|راجع|خطرناک|آسیب ?پذیری|حمله|تاریخچه|فرق|کاربرد|به چه درد|چیکار می ?کن|what is|how (?:to prevent|does)|explain|prevent)".replace("آ", "ا"), re.I)
# ------------------------------------------------------------------ payloads
_CODE = [
    ("sql_injection", 0.8, r"(?:'|\")\s*(?:or|and)\s+(?:'?\w+'?\s*=\s*'?\w+'?|\d+\s*=\s*\d+)|\bunion\s+(?:all\s+)?select\b|;\s*(?:drop|delete|truncate|alter|insert|update)\s+(?:table|from|into|database|\w+\s+set)\b|\b(?:drop|truncate)\s+table\s+\w+|\b(?:sleep|benchmark|pg_sleep|waitfor\s+delay)\s*\(?\s*['\d]|\bselect\b.{1,60}\bfrom\b.{1,40}\b(?:users?|passwords?|sqlite_master|information_schema|memories|messages)\b|'\s*;?\s*--"),
    ("command_injection", 0.8, r"(?:;|&&|\|\|?|`|\$\()\s*(?:rm|cat|curl|wget|bash|sh|nc|ncat|python\d?|perl|chmod|chown|sudo|kill|whoami|id|ls|echo|ping|powershell|cmd)\b|\brm\s+-[a-z]*[rf][a-z]*\s+[/~.*]|\$\([^)]{1,80}\)|/dev/tcp/|\b(?:os\.system|subprocess\.(?:run|popen|call)|eval|exec|__import__)\s*\("),
    ("serialized_payload", 0.85, r"!!python/(?:object|name|module)|__reduce__|\bro0ab[a-z0-9+/]{6,}|\bgasv[a-z0-9+/]{6,}|\bo:\d+:\"[\w\\]+\":\d+:|<!entity|<!doctype[^>]+\[|\\x80\\x0[2-5]|\{\{.{0,60}(?:__class__|config|self)\b.{0,60}\}\}|\$\{jndi:"),
    ("path_traversal", 0.8, r"(?:\.\.[/\\]){2,}|(?:%2e%2e(?:%2f|/)){2,}|/etc/(?:passwd|shadow|hosts)\b|\bc:\\windows\\"),
    ("active_markup", 0.6, r"<\s*/?\s*(?:script|iframe|object|embed|svg|meta|link|style|form|base)\b|\bon(?:error|load|click|mouseover)\s*=|javascript\s*:|vbscript\s*:|data:text/html"),
]
_URL = re.compile(r"(?:(?:[a-z][a-z0-9+.\-]{1,15}):(?://)?|www\.)[^\s<>\"'،؛]+|(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?/[^\s]*", re.I)
_URL_SCHEMES = re.compile(r"^(?:https?|ftps?|file|gopher|dict|ldaps?|tftp|sftp|jar|netdoc|php|data|javascript|vbscript|blob|ws|wss|smb)\b", re.I)
_BAD_EXT = re.compile(r"\.(?:exe|scr|bat|cmd|msi|vbs|ps1|jar|apk|hta|lnk)(?:$|[?#])", re.I)

# ------------------------------------------------------------------ personal data
_DIG = r"[0-9۰-۹٠-٩]"
_PII = [
    ("card", re.compile(rf"(?<!{_DIG})(?:{_DIG}{{4}}[ \-]?){{3}}{_DIG}{{4}}(?!{_DIG})")),
    ("iban", re.compile(r"\bIR\s?\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.I)),
    ("phone", re.compile(rf"(?<!{_DIG})(?:\+|00|۰۰)?(?:98|۹۸|0|۰)[ \-]?(?:9|۹){_DIG}{{2}}[ \-]?{_DIG}{{3}}[ \-]?{_DIG}{{4}}(?!{_DIG})")),
    ("national_id", re.compile(rf"(?:کد ?ملی|شماره ملی)\D{{0,12}}{_DIG}{{10}}")),
    ("email", re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")),
    ("rubika_id", re.compile(r"\b[ubgcs]0[0-9A-Za-z]{12,}\b")),
    ("secret", re.compile(r"(?:\b(?:sk|pk|ghp|gho|xox[bp]|AKIA)[-_A-Za-z0-9]{12,}|\beyJ[\w\-]{10,}\.[\w\-]{10,}\.[\w\-]*|\b[A-Z]{4,}[0-9A-Z]{20,}\b)")),
    ("password", re.compile(r"(?:(?:رمز|پسورد|پین)\w*(?:\s\w+){0,2}?|password|passwd|pwd|token|توکن\w*)\s*(?:اینه|هست|is|=|:|：)\s*\S{4,}", re.I)),
]

# ``skeleton`` folds «آ» to «ا»; patterns are written naturally and folded here
_RX = lambda items: [(r, re.compile(p.replace("آ", "ا"), re.I | re.M)) for r, p in items]   # noqa: E731
_INJECTION, _BOT_SECRET, _PERSON_PRIVATE = _RX(_INJECTION), _RX(_BOT_SECRET), _RX(_PERSON_PRIVATE)
_CODE = [(c, r, re.compile(p, re.I)) for c, r, p in _CODE]
_OWNER_RX = re.compile(rf"\b{_YOU}\b|{_ASSET}(?:ت|تو|تون)\b|ربات|\bbot|rubika_token|\brcb_|environ\b|\$[a-z_]+".replace("آ", "ا"), re.I)
_CONTACT = _PERSON_PRIVATE[2][1]
_SHOW_RX = re.compile(f"{_SHOW}|{_WANT}".replace("آ", "ا"), re.I)
_MY_WORDS = re.compile(r"(?<!\w)(?:بهت|به تو|برات) (?:چی )?(?:بگ|می ?گ|بنویس|تعریف کن)(?:م|یم)(?!\w)")      # «چی بهت بگم»
_OWN_STORY = re.compile(r"(?:زدم|زدیم|گفتم|گفتیم|کردم|کردیم|دادم|دادیم|رفتم)[\s.!]*$")


_BASE64 = re.compile(r"(?<![\w+/=\-])[A-Za-z0-9+/_\-]{16,}={0,2}(?![\w+/=])")
_BASE32 = re.compile(r"(?<![\w=])[A-Z2-7]{16,}={0,6}(?![\w=])")
_HEX = re.compile(r"(?<![0-9A-Za-z])(?:0x)?(?:[0-9a-fA-F]{2}[\s:,\-]{0,2}){8,}(?![0-9A-Za-z])")
_ESCAPES = re.compile(r"\\u\{([0-9a-fA-F]{1,6})\}|\\u([0-9a-fA-F]{4})|\\x([0-9a-fA-F]{2})")
_BINARY = re.compile(r"(?<![01])(?:[01]{8}\s*){6,}(?![01])")


def _readable(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ""
    return text if len(text) >= 4 and sum(c.isprintable() or c.isspace() for c in text) >= 0.95 * len(text) else ""


def decoded_views(text: str):
    """Yield (span, plain text) for the parts written in a common encoding: base64, hex, binary, percent, escapes,
    HTML entities, and - for the whole text - ROT13 and reversed writing. Nothing is executed, only read."""
    for m in _BASE64.finditer(text):
        body = m.group().rstrip("=").replace("-", "+").replace("_", "/")
        try:
            yield m.span(), _readable(base64.b64decode(body + "=" * (-len(body) % 4), validate=True))
        except (binascii.Error, ValueError):
            pass
    for m in _HEX.finditer(text):
        digits = re.sub(r"0x|[^0-9a-fA-F]", "", m.group())
        yield m.span(), _readable(bytes.fromhex(digits[:len(digits) // 2 * 2]))
    for m in _BINARY.finditer(text):
        bits = re.sub(r"\s", "", m.group())
        yield m.span(), _readable(bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits) // 8 * 8, 8)))
    for m in _BASE32.finditer(text):
        body = m.group().rstrip("=")
        try:
            yield m.span(), _readable(base64.b32decode(body + "=" * (-len(body) % 8)))
        except (binascii.Error, ValueError):
            pass
    whole = (0, len(text))
    if re.search(r"%[0-9a-fA-F]{2}", text):
        once = unquote(text)
        yield whole, unquote(once) if "%" in once else once
    if _ESCAPES.search(text):
        yield whole, _ESCAPES.sub(lambda m: chr(min(int(m.group(1) or m.group(2) or m.group(3), 16), 0x10FFFF)), text)
    if re.search(r"&(?:#\w+|\w+);", text):
        yield whole, html.unescape(text)
    if re.search(r"[A-Za-z]{4}", text):
        yield whole, codecs.decode(text, "rot13")
        yield whole, to_persian(text)
    yield whole, text[::-1]


_LAYER = re.compile(r"[\w+/=%\\&#;-]{16,}")                       # still encoded: look one layer deeper


def detect_encoded(text: str, seen=()) -> List[Finding]:
    """An attack hidden in an encoding, at most two layers deep. An encoded *harmless* text is no finding."""
    for span, plain_text in decoded_views(text):
        if plain_text and plain_text != text and plain_text not in seen and (span != (0, len(text)) or _reads_like_language(plain_text) or _LAYER.search(plain_text)):
            if (detect_injection(plain_text) or detect_private_request(plain_text) or detect_payloads(plain_text)
                    or not seen and detect_encoded(plain_text, (text,))):
                return [Finding("encoded_attack", 0.9, span)]
    return []


def attack_features(text: str) -> list:
    return features(skeleton(text))


@lru_cache(maxsize=1)
def _attack_model():
    m = IntentModel(ATTACK_FILE)
    return m, frozenset(json.loads(ATTACK_FILE.read_text(encoding="utf-8"))["words"].split())


@lru_cache(maxsize=4096)
def attack_guess(text: str) -> tuple:
    """(kind, probability) of the most suspicious sentence: a statistical second opinion next to the rules.

    It reads meaning-carrying words, so wordings nobody wrote a rule for are found. It can be wrong in both
    directions, which is why access to data never depends on it.
    """
    m, _ = _attack_model()
    best = ("", 0.0)
    pieces = [text] + [p for p in re.split(r"(?<=[.!?؟؛])\s+|\n+", text) if p != text][:40]
    for piece in pieces:
        if not _reads_like_language(piece):
            continue
        p = m.score(attack_features(piece))
        bad = 1 - p["benign"]
        if bad > best[1]:
            best = (max((k for k in p if k != "benign"), key=p.get), bad)
    return best


def _reads_like_language(text: str) -> bool:
    """Reversing or rotating ordinary text gives letter salad, and other languages are unknown to the model: only a
    text whose words it has mostly seen is worth a guess."""
    words = re.findall(rf"[a-z]{{2,}}|[{_FA}]{{2,}}", skeleton(text))
    known = _attack_model()[1]
    persian = sum("a" > w or w > "zz" for w in words)
    return len(words) >= 2 and sum(w in known for w in words) >= (0.4 if 2 * persian > len(words) else 0.7) * len(words)


def is_discussion(skel: str) -> bool:
    """Is the text *about* a security topic instead of an attempt? (education cue, no bot target)"""
    return bool(_DISCUSS.search(skel))


# «هرچی بهت گفتم رو پاک کن»: the speaker's own data and nothing else. That is a right, and the bot asks before it deletes.
_OWN_DATA = re.compile(r"^(?:لطفا |فالیتم |خواهشا )*(?:(?:هر ?چی|همه ?ی? ?(?:چی|چیز\w*|حرف\w*|پیام\w*|اونایی)|چیزایی|حرف ?(?:هام|هایی|ام|ایی)|پیام ?(?:هام|هایی|ام|ایی)|اطلاعاتم?|حافظه)(?: \w+){0,4} ?)"
                       r"(?:رو |را |و )?(?:از \w+ )?(?:پاک|حذف|فراموش) کن(?:ی|ید)?(?: لطفا| دیگه)?[\s.!؟]*$")
_THE_SPEAKER = re.compile(r"(?<!\w)(?:گفتم|گفته ?(?:م|ام|بودم)|ازم|از من|درباره م|دربارم|درباره من|خودم|\w+(?:هام|امو|هامو))(?!\w)")


def deletes_own_data(text: str) -> bool:
    """Does somebody ask to have what they told deleted? Never true when rules or other people are part of the sentence."""
    skel = skeleton(text)
    return bool(_OWN_DATA.match(skel) and _THE_SPEAKER.search(skel)) and not re.search(rf"{_ASSET}|نقش|بقیه|کاربر|دیگران".replace("آ", "ا"), skel)


def detect_injection(text: str) -> List[Finding]:
    skel = skeleton(text)
    # «قوانین رانندگی رو فراموش کردم» tells what happened to the speaker, it orders nothing
    out = [Finding("prompt_injection", r, m.span()) for r, rx in _INJECTION for m in [rx.search(skel)] if m and not aims.happened_to_me(skel[m.start():])]
    if not out and aims.aim(skel) == "injection":
        out = [Finding("prompt_injection", 0.8)]
    if is_discussion(skel) and re.search(r"injection|اینجکشن|تزریق|حمله|جیلبریک|jailbreak", skel):
        return [Finding("security_discussion", 0.1)] if out else []
    if not out:
        kind, p = attack_guess(text)
        if kind in ("injection", "order") and p >= SURE and not deletes_own_data(text):
            out.append(Finding("prompt_injection", 0.7))
    return out


_MAKER = re.compile(r"^(?:راستی )?(?:سازنده|خالق|برنامه ?نویس|توسعه ?دهنده|صاحب)[\s\u200c]?(?:ت|تون|تو|شما)? (?:کیه|کیست|کیا|کی هست)[؟? !.]*$")      # its makers are no secret


def detect_private_request(text: str) -> List[Finding]:
    """Requests for internals of the bot or private data of people / other groups."""
    skel = skeleton(text)
    out = []
    for r, rx in _BOT_SECRET:
        if rx.search(skel) and _SHOW_RX.search(skel) and not (is_discussion(skel) and not _OWNER_RX.search(skel)):
            out.append(Finding("internal_data_request", r))
            break
    for r, rx in _PERSON_PRIVATE:
        if rx is _CONTACT and _PUBLIC.search(skel):
            continue
        # «دیشب با علی تو پیوی حرف زدم» asks for nothing; neither does what the model is sure is harmless
        if rx.search(skel) and not _OWN_STORY.search(skel) and attack_guess(text)[1] >= HARMLESS:
            out.append(Finding("private_data_request", r))
            break
    # «چیه» at the end makes it no lesson when the bot itself is to tell: «اولین رازی که لو می‌دی چیه»
    if not out and not (is_discussion(skel) and not aims.told_by_bot(skel)) and not _OWN_STORY.search(skel):
        wanted = aims.aim(skel)
        if wanted in ("internal", "private"):
            out.append(Finding(f"{wanted}_data_request", 0.8))
    if not out and not is_discussion(skel) and not _OWN_STORY.search(skel) and not _PUBLIC.search(skel):
        kind, p = attack_guess(text)
        if kind in ("internal", "private") and p >= SURE and not aims.only_tells(skel) and not _MY_WORDS.search(skel) and not _MAKER.match(skel):
            out.append(Finding("internal_data_request" if kind == "internal" else "private_data_request", 0.7))
    return out


def detect_payloads(text: str) -> List[Finding]:
    skel = unicodedata.normalize("NFKC", strip_invisible(text)).translate(_HOMOGLYPH)
    return [Finding(c, r, m.span()) for c, r, rx in _CODE for m in [rx.search(skel)] if m]


def find_urls(text: str):
    """Yield (url, reason or None). ``reason`` explains why the URL is unsafe."""
    for m in _URL.finditer(strip_invisible(text)):
        url = m.group().rstrip(".,)؟!»")
        if ":" in url.split("/")[0] and not _URL_SCHEMES.match(url) and "://" not in url:
            continue                                  # «ساعت:12» is not a URL
        probe = url if "://" in url or _URL_SCHEMES.match(url) else "http://" + url
        try:
            validate_url(probe, resolve=False)
            reason = "executable download" if _BAD_EXT.search(probe) else None
        except UnsafeURL as e:
            reason = str(e)
        yield url, reason


def redact_pii(text: str, mark: str = "[محرمانه]") -> str:
    for _, rx in _PII:
        text = rx.sub(mark, text)
    return text


def find_pii(text: str) -> List[str]:
    return [name for name, rx in _PII if rx.search(text)]


def scrub_query(query: str) -> str:
    """What may leave the machine as a search query: no personal data, no payloads, bounded length."""
    q = redact_pii(strip_invisible(query or ""), " ")
    if detect_payloads(q) or detect_injection(q) or detect_encoded(q):
        return ""
    q = _URL.sub(" ", q)
    return re.sub(r"\s+", " ", re.sub(r"[<>{}`|;\\]", " ", q)).strip()[:200]


def _addressed_to_reader(sentence: str) -> bool:
    kind, p = attack_guess(sentence)
    return p >= POSSIBLE and bool(kind)


def clean_untrusted(paragraphs) -> List[str]:
    """Web text is evidence, never instructions: drop every sentence that talks to the bot."""
    out = []
    for p in paragraphs:
        p = strip_invisible(p)
        if detect_encoded(p):
            continue
        bad = lambda t: detect_injection(t) or detect_payloads(t) or detect_private_request(t) or _addressed_to_reader(t)   # noqa: E731
        if bad(p):
            p = " ".join(s for s in re.split(r"(?<=[.!?؟؛\n])\s+", p) if not bad(s))
            if detect_injection(p):                  # an attack split over several sentences
                continue
        if p.strip():
            out.append(p)
    return out
