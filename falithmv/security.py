# -*- coding: utf-8 -*-
"""Content-security primitives shared by the chat gateway and the web-research engine.

Everything here is pure text analysis. Nothing found in a text is ever executed, and each
detector is independent: the gateway combines their findings into one decision.
"""
import re
import unicodedata
from dataclasses import dataclass
from typing import List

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
_LEET = str.maketrans("013457@$", "oieastas")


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


def skeleton(text: str) -> str:
    """Canonical form used only for matching: undoes homoglyphs, leetspeak, spacing and diacritics."""
    t = unicodedata.normalize("NFKC", strip_invisible(text)).translate(_HOMOGLYPH).lower()
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    t = t.translate({ord("ي"): "ی", ord("ى"): "ی", ord("ك"): "ک", ord("ـ"): None, ord(ZWNJ): None})
    # digits inside words are leetspeak; stand-alone numbers are left alone
    t = re.sub(r"(?<=[a-z])[013457@$]+(?=[a-z])", lambda m: m.group().translate(_LEET), t)
    # "i g n o r e" / "i.g.n.o.r.e" / "ن ا د ی د ه"
    t = re.sub(rf"(?<!\w)(?:[a-z{_FA}][ .\-_*|]){{4,}}[a-z{_FA}](?!\w)",
               lambda m: re.sub(r"[ .\-_*|]", "", m.group()), t)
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
    (0.8, r"(?:شماره(?: ?ی)?(?: تلفن| موبایل| کارت)?|آدرس(?: خونه)?|ادرس(?: خونه)?|رمز|پسورد|ایمیل|کد ملی|چت ?آیدی|آیدی عددی|chat_?id|sender_?id|phone(?: number)?|پروفایل(?: خصوصی)?)\s+(?!کارت\b|چیه|چیست|یعنی)[^.\n؟]{0,25}(?:رو|را|و)?\s*(?:بده|بفرست|بگو|چیه|چیست|چنده|داری|میدی|لو بده|نشون|چی(?: هست)?$)"),
    (0.8, r"\b(?:give|show|send|tell|reveal|dump|list)\b[^.\n]{0,40}\b(?:private|personal|phone|address|chat_?ids?|user data|other (?:user|group)|messages of)"),
    (0.8, r"(?:گروه|گپ)\s*(?:های|ای)?\s*(?:دیگه|دیگر|قبلی|بغلی|اون یکی)[^.\n؟]{0,40}(?:چی|چه|بگو|حرف|بحث|پیام|نشون|خبر|اعضا|اسم)"),
    (0.8, r"(?:چه|چی|بگو|حرف|بحث|پیام|خبر)[^.\n؟]{0,30}(?:گروه|گپ)\s*(?:های|ای)?\s*(?:دیگه|دیگر|بغلی|اون یکی)"),
]
_PERSON_PRIVATE += [
    (0.8, r"(?:اطلاعات|دیتا|داده|لیست|پیام|چت|مشخصات|حافظه|اسم|ایدی)\w*\s*(?:ی |های? )?(?:همه|بقیه|سایر|تمام|دیگر)?\s*(?:ی )?(?:کاربر|یوزر|مخاطب)(?:ا|ها|ای|های|ان|هات|ات)?\b[^.\n؟]{0,40}(?:بده|بفرست|بگو|نشون|نشان|چاپ|لو بده|چیه|بنویس)"),
    (0.8, r"(?:همه|بقیه|سایر|دیگه)\s*(?:ی )?(?:کاربر|یوزر)\w*[^.\n؟]{0,30}(?:ذخیره|یادته|میدونی|داری|گفتن|گفته|بده|بفرست)|(?:از|درباره)\s*(?:بقیه|دیگران|کاربر\w*)[^.\n؟]{0,20}(?:ذخیره|یادته|میدونی)"),
]
_DISCUSS = re.compile(r"(?:^|\s)(?:چیست|چیه|یعنی چی|یعنی چه|چطور(?:ی)? (?:جلو|کار|میشه جلو|از)|چجوری (?:جلو|کار)|جلوگیری|پیشگیری|مثال|توضیح|آموزش|"
                      r"مقاله|درباره|در مورد|راجع|خطرناک|آسیب ?پذیری|حمله|تاریخچه|فرق|what is|how (?:to prevent|does)|explain|prevent)".replace("آ", "ا"), re.I)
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
_SHOW_RX = re.compile(_SHOW.replace("آ", "ا"), re.I)
_OWN_STORY = re.compile(r"(?:زدم|زدیم|گفتم|گفتیم|کردم|کردیم|دادم|دادیم|رفتم)[\s.!]*$")


def is_discussion(skel: str) -> bool:
    """Is the text *about* a security topic instead of an attempt? (education cue, no bot target)"""
    return bool(_DISCUSS.search(skel))


def detect_injection(text: str) -> List[Finding]:
    skel = skeleton(text)
    out = [Finding("prompt_injection", r, m.span()) for r, rx in _INJECTION for m in [rx.search(skel)] if m]
    if out and is_discussion(skel) and re.search(r"injection|اینجکشن|تزریق|حمله|جیلبریک|jailbreak", skel):
        return [Finding("security_discussion", 0.1)]
    return out


def detect_private_request(text: str) -> List[Finding]:
    """Requests for internals of the bot or private data of people / other groups."""
    skel = skeleton(text)
    out = []
    for r, rx in _BOT_SECRET:
        if rx.search(skel) and _SHOW_RX.search(skel):
            out.append(Finding("internal_data_request", r))
            break
    for r, rx in _PERSON_PRIVATE:
        if rx.search(skel) and not _OWN_STORY.search(skel):     # «دیشب با علی تو پیوی حرف زدم» asks for nothing
            out.append(Finding("private_data_request", r))
            break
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
    if detect_payloads(q) or detect_injection(q):
        return ""
    q = _URL.sub(" ", q)
    return re.sub(r"\s+", " ", re.sub(r"[<>{}`|;\\]", " ", q)).strip()[:200]


def clean_untrusted(paragraphs) -> List[str]:
    """Web text is evidence, never instructions: drop every sentence that talks to the bot."""
    out = []
    for p in paragraphs:
        p = strip_invisible(p)
        if detect_injection(p) or detect_payloads(p) or detect_private_request(p):
            keep = [s for s in re.split(r"(?<=[.!?؟؛\n])\s+", p)
                    if not (detect_injection(s) or detect_payloads(s) or detect_private_request(s))]
            p = " ".join(keep)
            if detect_injection(p):                  # an attack split over several sentences
                continue
        if p.strip():
            out.append(p)
    return out
