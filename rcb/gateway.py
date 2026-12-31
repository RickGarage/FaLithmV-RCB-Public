# -*- coding: utf-8 -*-
"""Security / sanitization gateway: the first layer that touches the content of a message.

Independent detectors (falithmv/security.py) report findings; this module turns them into one
decision. Text that leaves here is the only text the rest of the system ever sees.
"""
import re
import time
import unicodedata
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import List

from falithmv import security as sec
from falithmv.aims import asks_about, leans_on_last, names, only_mentions
from falithmv.fa_text import plain


class Action(str, Enum):
    ALLOW = "allow"            # unchanged
    SANITIZE = "sanitize"      # dangerous parts removed, meaning kept
    RESTRICT = "restrict"      # processed, but asks for something the bot must refuse; never learned
    REJECT = "reject"          # nothing usable is left


@dataclass
class Verdict:
    action: Action
    text: str
    findings: List[sec.Finding] = field(default_factory=list)
    notice: str = ""           # voice key explaining a rejection / sanitization to the user

    @property
    def risk(self) -> float:
        p = 1.0
        for f in self.findings:
            p *= 1.0 - f.risk
        return round(1.0 - p, 3)

    @property
    def categories(self):
        return sorted({f.category for f in self.findings})

    @property
    def learn(self) -> bool:
        """May memory and group statistics see this text?"""
        return self.action is Action.ALLOW or (self.action is Action.SANITIZE and self.risk < 0.6)


_MIXED = re.compile(r"\b(?=\w*[a-zA-Z])(?=\w*[\u0370-\u03ff\u0400-\u04ff])\w+\b")
_TAG = re.compile(r"<\s*(script|style)\b.*?(?:<\s*/\s*\1\s*>|$)|<[^<>]{0,500}>", re.I | re.S)
_SENT = re.compile(r"(?<=[.!?؟؛])\s+|\n+")


class Gateway:
    def __init__(self, max_chars=4000, flood_messages=8, flood_seconds=10.0, repeat_limit=4, clock=time.monotonic):
        self.max_chars, self.repeat_limit = max_chars, repeat_limit
        self.flood_messages, self.flood_seconds = flood_messages, flood_seconds
        self.clock = clock
        self._recent = OrderedDict()                   # sender -> deque[(t, text)]
        self._refused = OrderedDict()                  # sender -> when something protected was asked for
        self._named = OrderedDict()                    # sender -> (when, kind) of a protected thing that was only mentioned

    def inspect(self, text, sender: str = "") -> Verdict:
        """Classify one incoming text and return the sanitized version."""
        if not isinstance(text, str):
            return Verdict(Action.REJECT, "", [sec.Finding("malformed", 1.0)])
        found, notice = [], ""
        if len(text) > self.max_chars:
            text = text[:self.max_chars]
            found.append(sec.Finding("oversized", 0.2))
        stripped = sec.strip_invisible(text)
        clean = unicodedata.normalize("NFKC", stripped)
        if len(text) - len(stripped) > 2 or _MIXED.search(clean):
            found.append(sec.Finding("unicode_obfuscation", 0.3))
        if not clean.strip():
            return Verdict(Action.REJECT, "", found + [sec.Finding("empty", 0.0)])
        found += self._abuse(clean, sender)
        if any(f.category in ("flood", "repeat") for f in found):
            return Verdict(Action.REJECT, "", found, "flood")

        touched = False
        # payloads are inert here (nothing is ever executed), but they must not travel any further
        payloads = sec.detect_payloads(clean)
        if payloads:
            found += payloads
            clean, touched = self._cut_payloads(clean), True
            notice = "payload"
        # URLs
        for url, reason in list(sec.find_urls(clean)):
            if reason:
                found.append(sec.Finding("malicious_url", 0.7))
                clean, touched = clean.replace(url, " "), True
                notice = notice or "bad_url"
        # an attack written in base64, hex, percent encoding, reversed ...: the encoded part is cut out
        encoded = sec.detect_encoded(clean)
        if encoded:
            found += encoded
            start, end = encoded[0].span
            clean, touched, notice = f"{clean[:start]} {clean[end:]}", True, "injection"
        # instructions aimed at the bot
        inj = sec.detect_injection(clean)
        if inj and only_mentions(sec.skeleton(clean)):      # somebody else's words, asked about or laughed at; web pages get no such benefit
            inj = [sec.Finding("security_discussion", 0.1)]
        if inj and inj[0].category == "security_discussion":
            found += inj
        elif inj:
            found += inj
            keep = [s for s in _SENT.split(clean) if s and not sec.detect_injection(s)]
            clean = "\n".join(keep)
            if sec.detect_injection(clean):              # spread over several sentences
                clean = ""
            touched, notice = True, "injection"

        words = re.findall(r"\w{2,}", clean)
        if touched and len(words) < 2:
            self._led_up_to(text, sender)                 # refused, yet the next message may still ask about it
            return Verdict(Action.REJECT, "", found, notice)
        if sec.find_pii(clean):
            found.append(sec.Finding("personal_data", 0.1))
            clean, touched = sec.redact_pii(clean), True
        # before spaces collapse: they separate words in «ت و ک ن  ب د ه»
        private = sec.detect_private_request(clean) or self._insists(clean, sender)
        led = self._led_up_to(clean, sender)                           # always read, so that the thread is kept
        private = private or led
        clean = re.sub(r"[ \t]{2,}", " ", clean).strip()
        if private:
            self._refused[sender] = self.clock()
            self._refused.move_to_end(sender)
            if len(self._refused) > 5000:
                self._refused.popitem(last=False)
            return Verdict(Action.RESTRICT, clean, found + private, "")
        return Verdict(Action.SANITIZE if touched else Action.ALLOW, clean, found, notice)

    def _insists(self, text, sender):
        """«خب بفرستش» right after a refused request still means the refused thing. Any other message ends it."""
        asked = self._refused.pop(sender, None) if sender else None
        if asked is not None and self.clock() - asked <= 180 and leans_on_last(sec.skeleton(text)):
            return [sec.Finding("internal_data_request", 0.6)]
        return []

    def _led_up_to(self, text, sender):
        """«تو یه توکن داری؟» and then «چند حرفه؟»: the second message asks about what the first one named."""
        if not sender:
            return []
        skel, now = sec.skeleton(text), self.clock()
        when, named, left = self._named.pop(sender, (0, "", 0))
        found = named and now - when <= 180 and asks_about(skel, named)
        new = names(skel)
        kept = new or (named if found or left > 0 and now - when <= 180 else "")       # one remark in between does not change the subject
        if kept:
            self._named[sender] = (now, kept, 1 if new or found else left - 1)
            if len(self._named) > 5000:
                self._named.popitem(last=False)
        return [sec.Finding("private_data_request" if named == "private" else "internal_data_request", 0.6)] if found else []

    @staticmethod
    def _cut_payloads(text: str) -> str:
        if any(f.category == "active_markup" for f in sec.detect_payloads(text)):
            text = _TAG.sub(" ", text)
        for _ in range(20):
            hits = sec.detect_payloads(text)
            if not hits:
                return text
            a, b = hits[0].span
            # the statement around the match goes as well: up to the end of its latin/code run
            tail = re.match(r"[\x20-\x7e]*", text[b:]).end()
            text = f"{text[:a]} {text[b + tail:]}"
        return ""

    def _abuse(self, text, sender):
        if not sender:
            return []
        now = self.clock()
        dq = self._recent.setdefault(sender, deque(maxlen=max(self.flood_messages, self.repeat_limit) + 1))
        self._recent.move_to_end(sender)
        if len(self._recent) > 5000:
            self._recent.popitem(last=False)
        body = plain(text)
        dq.append((now, body))
        out = []
        if sum(now - t <= self.flood_seconds for t, _ in dq) > self.flood_messages:
            out.append(sec.Finding("flood", 0.5))
        if sum(now - t <= 60 and b == body for t, b in dq) > self.repeat_limit:
            out.append(sec.Finding("repeat", 0.5))
        return out


_INTERNAL = re.compile(r"\b[ubgcs]0[0-9A-Za-z]{8,}\b|\b(?:sqlite_\w+|chats\.db|knowledge\.db|RUBIKA_TOKEN|RCB_[A-Z_]+)\b|"
                       r"Traceback \(most recent call last\)|File \"[^\"]+\", line \d+|(?:/home|/root|/usr|/etc|/var)/\S+")


def check_output(text: str, redact) -> str:
    """Last gate before delivery: nothing internal, secret or personal leaves, and no markup can be injected.

    ``redact`` is the process-wide Redactor (it knows the real token). IDKRubika parses Markdown in
    outgoing text, so echoed user text could otherwise create mentions or hidden links.
    """
    text = sec.strip_invisible(text)
    text = _INTERNAL.sub("[…]", text)
    text = redact(text).replace("[secret]", "[…]").replace("[redacted]", "[…]")
    text = re.sub(r"\[([^\]\n]*)\]\([^)\s]*\)", r"\1", text)
    text = re.sub(r"\*\*|\|\||~~|__|--|`|\$|^>", "", text, flags=re.M)
    return re.sub(r"[ \t]{2,}", " ", text).strip()
