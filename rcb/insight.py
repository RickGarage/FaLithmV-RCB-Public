# -*- coding: utf-8 -*-
"""Group awareness: learns topics, projects, mood and visible interaction patterns of ONE group.

Everything is counted from messages everybody in that group could read, decays over time, and is
reported with a confidence. Sensitive subjects (health, religion, politics, ...) are never recorded.
"""
import re
from dataclasses import dataclass

from falithmv.fa_text import L, keywords, plain

TOPICS = {
    "برنامه‌نویسی": "پایتون python جاوا java جاوااسکریپت javascript کدنویسی کد کدم کدش کدها برنامه‌نویسی برنامه‌نویس باگ دیباگ گیت git گیتهاب github api بک‌اند فرانت فریمورک django جنگو react ری‌اکت سرور دیتابیس sql لینوکس linux الگوریتم کامپایل کتابخونه docker داکر ترمینال ریفکتور",
    "هوش مصنوعی": "هوش‌مصنوعی یادگیری‌ماشین نورونی دیتاست چت‌بات llm gpt دیپ‌لرنینگ",
    "بازی": "گیم گیمر گیمینگ کالاف کالاف‌دیوتی کلش پابجی ماینکرفت فورتنایت رنک لول اسکواد ps5 ایکس‌باکس xbox استیم steam کنسول دیسکورد لوت minecraft pubg valorant ولورانت دوتا فیفا",
    "فوتبال": "فوتبال پرسپولیس استقلال رئال بارسا بارسلونا گل لیگ مربی دربی تیم‌ملی جام‌جهانی پنالتی مسی رونالدو آفساید",
    "ورزش": "باشگاه بدنسازی تمرین دویدن والیبال بسکتبال کشتی شنا کوهنوردی",
    "فیلم و سریال": "فیلم سریال انیمه سینما بازیگر کارگردان قسمت فصل نتفلیکس imdb دوبله زیرنویس اسپویل",
    "موسیقی": "آهنگ موزیک آلبوم خواننده کنسرت گیتار پیانو رپ پلی‌لیست ملودی",
    "درس و دانشگاه": "امتحان کنکور دانشگاه استاد جزوه تکلیف نمره معدل ترم کلاس درس ریاضی فیزیک شیمی پایان‌نامه تست",
    "کتاب": "کتاب رمان نویسنده داستان شعر کتابخونه",
    "بازار و ارز دیجیتال": "بیت‌کوین اتریوم کریپتو ارز صرافی بورس سهام دلار طلا تتر ترید تریدر btc",
    "گوشی و کامپیوتر": "گوشی آیفون سامسونگ شیائومی لپتاپ لپ‌تاپ کارت‌گرافیک رم پردازنده cpu gpu مانیتور ویندوز اندروید باتری",
    "سفر": "سفر مسافرت بلیط هتل شمال ویلا پرواز کمپ طبیعت‌گردی جنگل ساحل",
    "غذا": "غذا رستوران کباب پیتزا آشپزی کیک قورمه‌سبزی صبحونه ناهار شام قهوه کافه",
    "خودرو": "ماشین موتور تصادف گیربکس بنزین پژو پراید تعمیرگاه لاستیک",
}
KIND_OF = {"برنامه‌نویسی": "فنی", "هوش مصنوعی": "فنی", "گوشی و کامپیوتر": "فنی", "بازی": "گیمینگ", "درس و دانشگاه": "درسی",
           "فوتبال": "ورزشی", "ورزش": "ورزشی", "بازار و ارز دیجیتال": "مالی"}
_LEX = {plain(w): t for t, ws in TOPICS.items() for w in ws.split()}
SENSITIVE = re.compile(r"سرطان|افسردگی|افسرده|بیماری|بیمار|ایدز|دیابت|داروی?(?!خان|خون|ساز)|قرص|روانپزشک|روانشناس|باردار|سقط|اعتیاد|معتاد|"
                       r"مذهب|شیعه|سنی|بهایی|مسیحی|یهودی|کافر|نماز|خدا|پیامبر|امام|سیاس|انتخابات|رهبر|رژیم|اعتراض|اصلاحطلب|اصولگرا|"
                       r"همجنس|سکس|جنسی|گرایش|دوستدختر|دوستپسر|دوست دختر|دوست پسر|طلاق|خیانت|زندان|خودکشی|"
                       r"cancer|depress|religio|politic|gay|lesbian|suicid")
_STOP_TERM = set("سلام مرسی ممنون باشه آره نه بچه بچهها گروه فالیتم ربات امروز فردا دیروز الان وقتی همه خیلی واقعا کار چیز اینجا اونجا "
                 "میگم گفتم میشه نمیشه دارم داریم داره کردم کنم کنیم بیا بریم دیگه فقط خوبه خوبی مثل بعد قبل اره نظر سوال جواب کسی یکی کمک باز درست ببینم بفرست دیشب امشب".split())
_LAUGH = re.compile(r"😂|🤣|😆|😹|خخ|ههه|\bخنده|lol|haha", re.I)
_AGREE = re.compile(r"موافقم|دقیقا|درسته|حق با تو|راست میگی|ایول|دمت گرم|آفرین|همینه|عالی بود|باهات هستم")
_DISAGREE = re.compile(r"مخالفم|اشتباه میکنی|اشتباهه|غلطه|قبول ندارم|نه بابا|چرت|اصلا اینطور نیست|درست نیست|بیخود میگی|موافق نیستم")
_THANKS = re.compile(r"مرسی|ممنون|دمت گرم|دستت درد نکنه|تشکر")
_PROJECT = re.compile(rf"پروژه(?:ی)?\s+(?P<p>[{L}\w\-]+(?:\s+[{L}\w\-]+)?)")
_PROJECT_STOP = {"من", "ما", "رو", "را", "هم", "خوب", "خوبی", "جدید", "جدیدی", "این", "اون", "که", "چی", "چه", "داره", "داریم", "دارم", "بعدی",
                 "تموم", "تمومه", "به", "از", "با", "تو", "خیلی", "شد", "شده", "است", "هست", "بود", "گروه", "گروهه", "بچهها", "کجا", "مون", "ها", "های", "در", "برای"}
VOCATIVE = re.compile(rf"^(?:آقا |خانم )?(?P<n>[{L}]{{2,12}}) ?(?:جان|جون|خان|عزیز)(?![{L}])|^(?P<m>[{L}]{{2,12}})[،,] ")
NOT_NAME = {"بچهها", "رفیق", "داداش", "عزیزم", "خدا", "سلام", "ممنون", "مرسی", "آره", "نه", "خب", "بله", "باشه", "خوب", "دقیقا", "راستی", "ببین", "اره", "داش", "ای", "مامان", "بابا", "دوستان"}


def topics_of(text: str) -> dict:
    """{topic: hits} of a text."""
    p = plain(text)
    words = re.findall(rf"[{L}]+|[a-z0-9]+", p)
    out = {}
    for n in (1, 2):
        for i in range(len(words) - n + 1):
            w = "".join(words[i:i + n])
            t = _LEX.get(w) or next((_LEX[w[:-len(s)]] for s in ("های", "ها", "هام", "مون", "تون", "شون", "یی", "ی", "م", "ش", "و", "ه")
                                     if w.endswith(s) and len(w) - len(s) >= 3 and w[:-len(s)] in _LEX), None)
            if t:
                out[t] = out.get(t, 0) + 1
    return out


def match_topic(name: str):
    """Topic label for a user's wording («کدنویسی» -> «برنامه‌نویسی»)."""
    p = plain(name)
    for t in TOPICS:
        if plain(t) in p or (len(p) >= 3 and p in plain(t)):
            return t
    found = topics_of(name)
    return max(found, key=found.get) if found else None


@dataclass(frozen=True)
class Estimate:
    """A statement about the group together with the evidence behind it."""
    value: object
    confidence: float
    evidence: int


def _conf(hits: float, share: float = 1.0) -> float:
    return round(min(0.95, hits / (hits + 4.0)) * (0.5 + 0.5 * share), 2)


class GroupInsight:
    def __init__(self, store):
        self.store = store

    # ------------------------------------------------------------------ learning
    def observe(self, group_id, sender_id, text, ts, reply_to_sender="", signals=frozenset()):
        """``signals``: what rcb/behavior.py read in this message; they colour the edge between the two people."""
        p = plain(text)
        with self.store.tx() as c:
            c.execute("INSERT INTO members(group_id,sender_id,messages,last_ts) VALUES(?,?,1,?) ON CONFLICT DO UPDATE SET "
                      "messages=messages+1, last_ts=excluded.last_ts", (group_id, sender_id, ts))
            sig = {"laugh": bool(_LAUGH.search(text)), "question": "؟" in text or "?" in text,
                   "disagree": bool(_DISAGREE.search(p)), "thanks": bool(_THANKS.search(p))}
            c.execute("INSERT INTO group_stats VALUES(?,1,1,?,?,?,?,?) ON CONFLICT DO UPDATE SET total=total+1, "
                      + ",".join(f"{k}=decay({k},excluded.last_ts-last_ts)+excluded.{k}" for k in ("weight", *sig))
                      + ", last_ts=excluded.last_ts", (group_id, *map(float, sig.values()), ts))
            if reply_to_sender and reply_to_sender != sender_id:
                agree, dis = float(bool(_AGREE.search(p))), float(sig["disagree"])
                seen = {"replies": 1.0, "agree": agree, "disagree": dis, "helps": float("help" in signals), "jokes": float(bool(signals & {"laugh", "tease"})),
                        "heated": float(bool(signals & {"insult", "threat"})), "collab": float("collab" in signals)}
                c.execute(f"INSERT INTO edges(group_id,a,b,first_ts,last_ts,hits,{','.join(seen)}) VALUES(?,?,?,?,?,1,{','.join('?' * len(seen))}) ON CONFLICT DO UPDATE SET hits=hits+1, "
                          + ",".join(f"{k}=decay({k},excluded.last_ts-last_ts)+excluded.{k}" for k in seen) + ", last_ts=excluded.last_ts",
                          (group_id, sender_id, reply_to_sender, ts, ts, *seen.values()))
                m = VOCATIVE.match(p)
                name = m and (m.group("n") or m.group("m"))
                if name and name not in NOT_NAME:
                    self._alias(c, group_id, reply_to_sender, name, 0.3, ts)
            if SENSITIVE.search(p):
                return
            for topic, n in topics_of(text).items():
                self._bump(c, group_id, sender_id, topic, "topic", min(n, 3), ts)
            for w in keywords(p)[:12]:
                if 3 <= len(w) <= 20 and w not in _STOP_TERM and plain(w) not in _LEX and not w.isdigit():
                    self._bump(c, group_id, "", w, "term", 1, ts)
            if sig["laugh"]:                               # phrases that keep coming back with laughter: inside jokes
                words = [w for w in re.findall(rf"[{L}]+", p) if len(w) >= 3 and w not in _STOP_TERM][:12]
                for a, b in zip(words, words[1:]):
                    self._bump(c, group_id, "", f"{a} {b}", "joke", 1, ts)
            m = _PROJECT.search(p)
            if m:
                words = m.group("p").split()
                words = words[:1] if len(words) > 1 and words[1] in _PROJECT_STOP else words
                if words[0] not in _PROJECT_STOP and len(words[0]) > 2:
                    self._bump(c, group_id, "", " ".join(words), "project", 1, ts)

    @staticmethod
    def _bump(c, group_id, sender_id, topic, kind, n, ts):
        c.execute("INSERT INTO topics VALUES(?,?,?,?,?,?,?) ON CONFLICT DO UPDATE SET weight=decay(weight,excluded.last_ts-last_ts)+excluded.weight,"
                  "hits=hits+excluded.hits, last_ts=excluded.last_ts", (group_id, sender_id, topic, kind, float(n), n, ts))

    def _alias(self, c, group_id, sender_id, name, conf, ts):
        r = c.execute("SELECT alias, alias_conf FROM members WHERE group_id=? AND sender_id=?", (group_id, sender_id)).fetchone()
        if r and r["alias"] == name:
            conf = min(0.95, r["alias_conf"] + conf)
        elif r and r["alias_conf"] >= conf:
            return
        c.execute("INSERT INTO members(group_id,sender_id,alias,alias_conf,last_ts) VALUES(?,?,?,?,?) ON CONFLICT DO UPDATE SET "
                  "alias=excluded.alias, alias_conf=excluded.alias_conf", (group_id, sender_id, name, conf, ts))

    def set_alias(self, group_id, sender_id, name, ts):
        """The member said their own name in this group."""
        with self.store.tx() as c:
            c.execute("UPDATE members SET alias_conf=0 WHERE group_id=? AND sender_id=?", (group_id, sender_id))
            self._alias(c, group_id, sender_id, plain(name), 0.95, ts)

    # ------------------------------------------------------------------ reading
    def alias(self, group_id, sender_id):
        r = self.store.one("SELECT alias FROM members WHERE group_id=? AND sender_id=? AND alias_conf>=0.6", (group_id, sender_id))
        return r["alias"] if r else None

    def find_member(self, group_id, name):
        rows = self.store.q("SELECT sender_id FROM members WHERE group_id=? AND alias=? AND alias_conf>=0.6 ORDER BY last_ts DESC",
                            (group_id, plain(name)))
        return rows[0]["sender_id"] if len(rows) == 1 else None      # two people with one name: do not guess

    def member_count(self, group_id):
        return self.store.one("SELECT COUNT(*) n FROM members WHERE group_id=? AND messages>0", (group_id,))["n"]

    def topics(self, group_id, now, sender_id=None, kind="topic", limit=4):
        where, args = ("AND sender_id=?", [sender_id]) if sender_id else ("", [])
        rows = self.store.q(f"SELECT topic, SUM(decay(weight, ?-last_ts)) w, SUM(hits) h FROM topics WHERE group_id=? AND kind=? {where} "
                            "GROUP BY topic HAVING w >= 0.5 ORDER BY w DESC LIMIT 12", [now, group_id, kind] + args)
        total = sum(r["w"] for r in rows) or 1.0
        need = 2 if kind == "topic" else 3
        return [Estimate(r["topic"], _conf(r["w"], r["w"] / total), r["h"]) for r in rows
                if r["h"] >= need and r["w"] >= 0.12 * rows[0]["w"]][:limit]

    def talkers(self, group_id, topic, now, limit=3):
        rows = self.store.q("SELECT sender_id, decay(weight, ?-last_ts) w, hits FROM topics WHERE group_id=? AND topic=? AND kind='topic' "
                            "AND hits>=2 ORDER BY w DESC LIMIT ?", (now, group_id, topic, limit))
        return [Estimate(r["sender_id"], _conf(r["w"]), r["hits"]) for r in rows if r["w"] >= 0.2 * rows[0]["w"]]

    def pairs(self, group_id, now, limit=3):
        """Most active pairs, both directions required: a one-sided reply is not a conversation."""
        rows = self.store.q(
            "SELECT x.a, x.b, decay(x.replies,?-x.last_ts)+decay(y.replies,?-y.last_ts) w, "
            "decay(x.disagree,?-x.last_ts)+decay(y.disagree,?-y.last_ts) d, decay(x.agree,?-x.last_ts)+decay(y.agree,?-y.last_ts) g "
            "FROM edges x JOIN edges y ON y.group_id=x.group_id AND y.a=x.b AND y.b=x.a WHERE x.group_id=? AND x.a<x.b "
            "ORDER BY w DESC LIMIT 40", (now,) * 6 + (group_id,))
        return [Estimate((r["a"], r["b"], r["d"], r["g"]), _conf(r["w"] / 2), round(r["w"])) for r in rows if r["w"] >= 3.9][:limit]

    def disagreements(self, group_id, now, limit=2):
        """Repeated visible disagreement between two members - an observation about messages, not a relationship label."""
        return [e for e in self.pairs(group_id, now, 40) if e.value[2] >= 2.9 and e.value[2] / max(1, e.evidence) >= 0.3][:limit]

    def collaborators(self, group_id, now, limit=3):
        """Pairs who often reply to each other, rarely disagree and share a topic."""
        out = []
        for e in self.pairs(group_id, now, 40):
            a, b, d, _ = e.value
            shared = {t.value for t in self.topics(group_id, now, a)} & {t.value for t in self.topics(group_id, now, b)}
            if shared and d / max(1, e.evidence) < 0.2:
                out.append(Estimate((a, b, sorted(shared)[0]), e.confidence, e.evidence))
        return out[:limit]

    def partners(self, group_id, now, member, limit=3):
        """With whom one member exchanges replies most, both directions counted: value = (other, helps, jokes, heated)."""
        rows = self.store.q(
            "SELECT o, SUM(decay(replies,?-last_ts)) w, SUM(decay(helps,?-last_ts)) h, SUM(decay(jokes,?-last_ts)) j, SUM(decay(heated,?-last_ts)) x, SUM(hits) n "
            "FROM (SELECT b AS o, * FROM edges WHERE group_id=? AND a=? UNION ALL SELECT a AS o, * FROM edges WHERE group_id=? AND b=?) "
            "GROUP BY o ORDER BY w DESC LIMIT ?", (now,) * 4 + (group_id, member, group_id, member, limit))
        return [Estimate((r["o"], r["h"], r["j"], r["x"]), _conf(r["w"] / 2), r["n"]) for r in rows if r["w"] >= 2.9]

    def helpers(self, group_id, now, limit=3):
        """Who answered whose questions repeatedly: value = (helper, helped)."""
        rows = self.store.q("SELECT a, b, decay(helps,?-last_ts) w, hits FROM edges WHERE group_id=? ORDER BY w DESC LIMIT ?", (now, group_id, limit))
        return [Estimate((r["a"], r["b"]), _conf(r["w"]), round(r["w"])) for r in rows if r["w"] >= 2.5]

    def mood(self, group_id, now):
        """Estimate of the atmosphere, or None while there is too little evidence."""
        r = self.store.one("SELECT * FROM group_stats WHERE group_id=?", (group_id,))
        if not r or r["total"] < 15:
            return None
        rate = {k: r[k] / r["weight"] for k in ("laugh", "question", "disagree", "thanks")}
        label = ("heated" if rate["disagree"] >= 0.15 else "playful" if rate["laugh"] >= 0.2 else
                 "helpful" if rate["question"] >= 0.25 and rate["thanks"] >= 0.06 else
                 "curious" if rate["question"] >= 0.3 else "calm")
        return Estimate(label, _conf(r["total"] / 4), r["total"])

    def kind(self, group_id, now):
        top = self.topics(group_id, now, limit=1)
        return Estimate(KIND_OF.get(top[0].value, "دورهمی"), top[0].confidence, top[0].evidence) if top else None
