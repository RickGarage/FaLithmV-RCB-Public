"""Structured logging whose last step is a redaction filter: tokens, ids and personal data never reach a log."""
import json
import logging
import re
import sys

from falithmv.security import redact_pii

_TOKEN_IN_URL = re.compile(r"(botapi\.rubika\.ir/v\d+/)[^/\s'\"]+", re.I)
_WEBHOOK = re.compile(r"(/webhook/)[^/\s'\"]+(?=/(?:update|inline))")
_CHAT_ID = re.compile(r"\b([bucgs])0[0-9A-Za-z]{6,}\b")


class Redactor:
    """Knows the concrete secrets of this process and the general shapes of the rest."""

    def __init__(self, secrets=()):
        self.secrets = [s for s in secrets if s and len(s) >= 6]

    def __call__(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "[secret]")
        text = _WEBHOOK.sub(r"\1[secret]", _TOKEN_IN_URL.sub(r"\1[secret]", text))
        return redact_pii(_CHAT_ID.sub(r"\1:[id]", text), "[redacted]")


class RedactingFormatter(logging.Formatter):
    def __init__(self, redact: Redactor, as_json: bool = False):
        super().__init__("%(asctime)s %(levelname)s %(name)s %(message)s")
        self.redact, self.as_json = redact, as_json

    def format(self, record):
        if self.as_json:
            row = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name,
                   "msg": record.getMessage(), **getattr(record, "fields", {})}
            if record.exc_info:
                row["exc"] = self.formatException(record.exc_info)
            return self.redact(json.dumps(row, ensure_ascii=False))
        fields = " ".join(f"{k}={v}" for k, v in getattr(record, "fields", {}).items())
        return self.redact(super().format(record) + (" " + fields if fields else ""))


def setup_logging(level: str, as_json: bool, secrets=(), stream=None) -> Redactor:
    """Installs one root handler, so records of idk_rubika, requests and urllib3 are redacted as well."""
    redact = Redactor(secrets)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(RedactingFormatter(redact, as_json))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("urllib3").setLevel("WARNING")
    return redact


def event(log: logging.Logger, level: int, category: str, **fields):
    """One structured line, e.g. event(log, INFO, "reply_sent", ms=12). Never pass message text."""
    log.log(level, category, extra={"fields": fields})
