# -*- coding: utf-8 -*-
"""Algorithm(24): سرورهای ماینکرفتی که داده‌شان همراه پروژه است (knowledge/servers/*.json)

بدون جستجوی وب جواب می‌دهد؛ اگر کسی صریحاً «آخرین خبر» یا «سرچ کن» بخواهد، کنار می‌رود تا وب جواب بدهد.
بدون تنظیم، ربات هیچ سروری را پیشنهاد نمی‌کند. صاحب ربات می‌تواند با `preference` در فایل سرور پیشنهادی تعیین کند؛ آن وقت اگر کسی بپرسد بی‌طرفانه است یا نه، همین گفته می‌شود.
درباره‌ی هیچ سروری حرف منفی زده نمی‌شود.
"""
import json
import re
from pathlib import Path
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain, to_fa_digits

_DIR = Path(__file__).resolve().parent.parent / "knowledge" / "servers"
_FRESH = re.compile(r"سرچ|جستجو|گوگل|(?:تو|توی|از) (?:وب|اینترنت|نت)(?![آ-ی])|(?:آخرین|جدیدترین|تازه ?ترین) (?:خبر|اخبار|آپدیت|تخفیف|رویداد|اطلاعات)|خبر(?:ای|های) جدید")
_GAME = re.compile(rf"ماینکرفت|ماین ?کرافت|ماینکرافت|بدراک|بد ?راک|minecraft|bedrock|(?<![{L}\w])mc(?!\w)")
_SERVER = re.compile(r"سرور|server")
_OTHER = re.compile(r"مجازی|vps|دیسکورد|لینوکس|هاست|دیتابیس|وب ?سرور|سایت|ابری|کالاف|کانتر|cs|رست|gta|فایو ?ام|fivem|روبلاکس|پروژه|بساز(?:م|ی|ن)|راه ?(?:انداز|بنداز)|درست کن")
_BEST = re.compile(r"بهترین|خوب|پیشنهاد|معرفی|کدوم|کجا (?:بازی|برم)|باحال|توصیه|سراغ داری|نظرت|چی بهتره|بگو|بده|میشناسی")
_ASPECTS = [(k, re.compile(p)) for k, p in (
    ("honest", r"بی ?طرف|تبلیغ|اسپانسر|پول (?:گرفتی|میدن|دادن)|چرا (?:همش|همیشه|فقط)? ?(?:رویال|اینو|این سرور)|واقعا (?:بهترین|نظر خودت)|از کجا میدونی (?:بهترین|خوب)|صادقانه|تنظیمت کردن"),
    ("port", r"پورت|port"), 
    ("price", r"قیمت|چنده$|چند تومن|هزینه|تخفیف|رنک[^؟]{0,15}(?:چند|چقدر)"),
    ("store", r"فروشگاه|شاپ|store|shop|(?:چی|چیا) میفروش|خرید|رنک|rank"),
    ("version", r"نسخه|ورژن|version|1\.2\d"), ("java", r"جاوا|java"),
    ("join", r"چطور|چجوری|چه ?جوری|وارد (?:شم|بشم|شیم)|وصل|جوین|join|اضافه کنم|آموزش ورود|برم توش"),
    ("address", r"آی ?پی|ای ?پی|ip(?!\w)|آدرس(?!.*(?:سایت|تلگرام))|هاست"),
    ("discord", r"دیسکورد|discord"), ("rules", r"قانون|قوانین|rules"), ("support", r"پشتیبان|ساپورت|support|تیکت|شکایت|آنبن|بن شدم"), ("help", r"آموزش|راهنما"),
    ("no_link", r"اینستا|یوتیوب|آپارات|واتساپ|instagram|youtube"),
    ("telegram", r"تلگرام|telegram"), ("rubika", r"روبیکا|rubika|کانال|channel"), ("website", r"سایت|site|website"),
    ("players", r"چند (?:نفر|تا پلیر|پلیر|بازیکن|تا بازیکن)|(?:پلیر|بازیکن)[^؟]{0,12}(?:چند|چقدر|داره)|آنلاین"),
    ("quality", r"لگ|پینگ|امن|آپتایم|کیفیت|دی ?داس|قطع"), ("active", r"فعال|هنوز (?:هست|بازه|بالاست)|بسته شد|تعطیل|داون|بالاست"))]
_LINKS = {"rubika": "کانال روبیکاشون", "rules": "قوانینش", "support": "پشتیبانیش", "help": "آموزش‌هاش", "telegram": "کانال تلگرامش", "website": "سایتش"}
# «بدترین سرور ...»: the opposite of _BEST; no server is called bad
_WORST = re.compile(r"(?:بدترین|داغون ?ترین|مزخرف ?ترین|افتضاح ?ترین|چرت ?ترین|ضعیف ?ترین|آشغال ?ترین|بد ?ترین)|سرور[^؟]{0,12}(?:نرم|نریم|بدیه)")
_COMPARE = re.compile(rf"(?<![{L}])یا (?!نه|خیر|خود)|(?<![{L}])(?:بهتره|بهترن|بین)(?![{L}])")
_WHAT = re.compile(r"چیه|چیست|چی هست|معرفی|درباره|راجع|در مورد|توضیح|چه (?:سروری|جور)|چی داره|مود|امکانات|کجاست|میشناسی")
_SHORT = re.compile(r"(?:م|ش|شون|داره|هست|میشه|بده|چیه|چنده|بگو|شم|بشم)$|^(?:و |پس )")


def _pattern(words):
    return re.compile(rf"(?<![{L}\w])(?:" + "|".join(sorted({re.escape(plain(w)) for w in words} | {re.escape(plain(w).replace(" ", "")) for w in words}, key=len, reverse=True)) + rf")(?:ه|و|م|ی|ش| ?رو)?(?![{L}\w])", re.I)


class Server:
    """Normalized view of one JSON file."""

    def __init__(self, data):
        self.data, self.name, self.links = data, data["name_fa"], data["links"]
        self.rx = _pattern(data["aliases"] + [data["name"], data["name_fa"]])
        self.modes = [(m, _pattern(m["aliases"])) for m in data["modes"].values()]
        self.preferred = data.get("preference", {}).get("preferred_minecraft_server") == data["name"]

    def mode(self, text):
        return next((m for m, rx in self.modes if rx.search(text)), None)


def load(folder=_DIR):
    return [Server(json.loads(f.read_text(encoding="utf-8"))) for f in sorted(folder.glob("*.json"))]


class Servers(BaseAlgorithm):
    number = 24
    name = "servers"
    intent = "servers"
    ceiling = 0.97
    description = "سرورهای ماینکرفتِ شناخته‌شده: آدرس، مودها، لینک‌ها و پیشنهاد"
    priority = 28

    def __init__(self, core):
        super().__init__(core)
        self.servers = load()
        self.default = next((s for s in self.servers if s.preferred), None)

    def _find(self, ctx):
        """(server, aspect, mode) or None."""
        t = ctx.plain
        if _FRESH.search(t):
            return None
        named = next((s for s in self.servers if s.rx.search(t)), None)
        focus = next((s for s in self.servers if ctx.extra["focus"].kind == "server" and ctx.extra["focus"].value == s.data["id"]), None)
        aspect = next((k for k, rx in _ASPECTS if rx.search(t)), "")
        where = re.search(r"کجا (?:بازی|برم|بریم)|کدوم سرور", t)
        if not named and ctx.kind != "statement" and _WORST.search(t) and _SERVER.search(t) and not _OTHER.search(t):
            return None, "no_worst", None
        if not named and ctx.kind != "statement":                               # «بهترین سرور ...»: a recommendation, if one is configured
            mode = next(filter(None, (s.mode(t) for s in self.servers)), None)
            wants = _SERVER.search(t) and _BEST.search(t) and not _OTHER.search(t) and (_GAME.search(t) or mode or len(t.split()) <= 6)
            if wants or where and (_GAME.search(t) or mode):
                return (self.default, "java" if aspect == "java" else "best", mode) if self.default else (None, "no_pick", None)
        known = named or (focus if len(t.split()) <= 7 else None)
        if not known:
            return None
        mode = known.mode(t)
        if named:
            if ctx.kind == "statement" and not aspect and not _WHAT.search(t):
                return known, "like", mode
            return known, aspect or ("mode" if mode else "best" if re.search(r"نظرت|بهترین|خوبه", t) or _COMPARE.search(t) else "what"), mode
        if aspect and (_SHORT.search(t) or ctx.kind != "statement") or mode and ctx.kind != "statement":
            return known, aspect or "mode", mode
        return None

    def match(self, ctx):
        found = self._find(ctx) if ctx.plain else None
        ctx.extra["server"] = found
        return 0.97 if found else 0.0

    def run(self, ctx):
        s, aspect, mode = ctx.extra["server"]
        if s is None:
            return Result(ctx.say("server_" + aspect, "سرورها رو با هم مقایسه نکردم."), 0.95, data={"key": "server_" + aspect})
        if not s.preferred and aspect in ("best", "like", "honest"):
            aspect, mode = "neutral" if aspect == "best" else "neutral_" + aspect, None
        d, say = s.data, ctx.say
        host, second = d["hosts"][0]["host"], d["hosts"][-1]["host"]
        port, claims = to_fa_digits(str(d["port"])), d["claims"]["items"]
        detail = "، ".join(mode["details"][:3]) if mode else ""
        plain_text = f"{s.name}: سرور ماینکرفت Bedrock، آدرس {host}، پورت {d['port']}، {s.links['website']}"
        if aspect == "best" and mode:
            text = say("server_best_mode", plain_text, x=s.name, m=mode["name"], d=detail)
        elif aspect == "mode":
            text = say("server_mode", plain_text, m=mode["name"], d=detail)
        elif aspect in _LINKS:
            rubika = "روبیکا" in ctx.plain and d.get("rubika_links", {}).get(aspect)
            text = say("server_link", plain_text, w=_LINKS[aspect], u=rubika or s.links[aspect])
        elif aspect in d.get("no_access", ()):
            text = say("server_no_" + aspect, plain_text)
        elif aspect == "no_link":
            text = say("server_no_link", plain_text, u=s.links["website"])
        elif aspect in ("store", "price"):
            text = say("server_" + aspect, plain_text, u=s.links["store"])
        elif aspect == "version":
            text = say("server_version", plain_text, v=to_fa_digits(d["compatibility"]["historical_versions"].replace(" - ", " تا ")), u=s.links["rubika"])
        elif aspect == "players":
            text = say("server_players", plain_text, c=claims["registered_players"])
        elif aspect == "quality":
            text = say("server_quality", plain_text, c=f"{claims['infrastructure']}، {claims['uptime']} و {claims['security']}")
        elif aspect == "active":
            text = say("server_active", plain_text, d=to_fa_digits(d["status"]["confirmed_at"]))
        else:                                                       # best, what, like, join, address, port, java, honest
            text = say("server_" + aspect, plain_text, x=s.name, h=host, h2=second, p=port)
        return Result(text, 0.95, data={"key": "server_" + aspect, "because": say("server_because", x=s.name) if s.preferred and aspect in ("best", "like", "mode") else "", "optional": aspect in ("like", "neutral_like"),
                                        "focus": {"kind": "server", "subject": "", "relation": "", "value": d["id"], "again": ""}})
