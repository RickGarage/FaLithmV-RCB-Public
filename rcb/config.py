"""Bot settings, read from environment variables (optionally from a local ``.env`` file)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from falithmv.config import Config as EngineConfig

from .behavior import parse_weights

ROOT = Path(__file__).resolve().parent.parent
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class ConfigError(ValueError):
    """An environment variable has an unusable value."""


def load_dotenv(path=ROOT / ".env") -> None:
    """Minimal .env reader; variables that already exist in the environment win."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _env(name, default, kind=str, low=None, high=None):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        if kind is bool:
            if raw.lower() not in _TRUE | _FALSE:
                raise ValueError
            return raw.lower() in _TRUE
        value = kind(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a valid {kind.__name__}") from None
    if (low is not None and not value >= low) or (high is not None and not value <= high):       # «not >=» also catches nan
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value


def _numbers(name, default) -> tuple:
    """«30,5,3» with as many positive numbers as the default has."""
    raw = os.environ.get(name, "").strip()
    parts = [p.strip() for p in raw.split(",")] if raw else []
    if raw and (len(parts) != len(default) or not all(p.isascii() and p.isdigit() and int(p) > 0 for p in parts)):
        raise ConfigError(f"{name} must be {len(default)} positive numbers like {','.join(map(str, default))}")
    return tuple(map(int, parts)) or default


def _weights(name):
    raw = os.environ.get(name, "").strip()
    try:
        return parse_weights(raw) if raw else None
    except ValueError as e:
        raise ConfigError(f"{name}: {e}") from None


@dataclass
class Settings:
    token: str = field(default="", repr=False)
    api_base: str = "https://botapi.rubika.ir/v3/"
    data_dir: Path = ROOT / "data"
    log_level: str = "INFO"
    log_json: bool = False

    # receiving updates
    mode: str = "polling"                     # polling | webhook
    poll_interval: float = 1.0
    drop_pending: bool = True                 # skip what was sent while the bot was offline
    max_reply_age: float = 600.0              # older messages are learned from but not answered
    webhook_url: str = ""
    webhook_host: str = "127.0.0.1"
    webhook_port: int = 8787
    webhook_secret: str = field(default="", repr=False)

    # conversation
    bot_names: tuple = ("فالیتم", "فالیثم", "فلیتم", "falithmv", "falithm", "rcb")
    participation: str = "balanced"           # quiet | balanced | active
    group_cooldown: float = 45.0              # between two unsolicited replies in one group
    followup_window: float = 90.0             # a member may continue without repeating the bot's name
    batch_window: float = 1.2
    batch_max_wait: float = 4.0
    batch_max_messages: int = 8
    concurrency: int = 4
    response_timeout: float = 40.0
    max_reply_chars: int = 3500
    send_attempts: int = 7                    # with growing pauses this survives about 45 s without network

    # personality (0..1)
    humor: float = 0.4
    emoji: float = 0.35
    warmth: float = 0.6
    use_first_name: bool = False              # profile names in groups; each person must agree as well
    seed: int = 0                             # 0 = random; anything else makes wording reproducible

    # memory
    history_messages: int = 300               # per chat
    history_days: int = 14
    memory_days: int = 180
    max_memories: int = 60                    # per member and scope
    focus_minutes: int = 20
    learn_groups: bool = True
    member_profiles: bool = True              # how members behave in a group, counted per group (needs learn_groups)
    project_followups: bool = True            # «پروژه‌ت به کجا رسید؟», at most once a day per person and once a week per project
    profile_days: int = 30                    # rolling observation window
    profile_half_life: float = 14.0           # days after which an observation counts half
    profile_preliminary: tuple = (10, 2)      # substantive messages, sessions for a first impression
    profile_stable: tuple = (30, 5, 3)        # substantive messages, sessions, days for a dependable one
    behavior_weights: dict = None             # dimension -> {signal: weight}, see rcb/behavior.py
    half_life_days: float = 21.0
    backup: bool = True

    # security
    max_input_chars: int = 4000
    flood_messages: int = 8
    flood_seconds: float = 10.0
    repeat_limit: int = 4

    engine: EngineConfig = field(default_factory=EngineConfig)

    def __post_init__(self):
        self.data_dir = Path(self.data_dir)
        if self.mode not in ("polling", "webhook"):
            raise ConfigError("RCB_MODE must be polling or webhook")
        if self.participation not in ("quiet", "balanced", "active"):
            raise ConfigError("RCB_PARTICIPATION must be quiet, balanced or active")
        if not self.api_base.startswith(("https://", "http://")):
            raise ConfigError("RUBIKA_API_BASE must be an address that starts with https://")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "chats.db"

    @classmethod
    def from_env(cls) -> "Settings":
        d = cls()
        data = Path(_env("RCB_DATA_DIR", str(d.data_dir))).expanduser().resolve()
        e = d.engine
        names = tuple(n.strip().lower() for n in _env("RCB_BOT_NAMES", ",".join(d.bot_names)).split(",") if n.strip())
        providers = tuple(p.strip() for p in _env("RCB_SEARCH_PROVIDERS", ",".join(e.providers)).split(",") if p.strip())
        return cls(
            token=_env("RUBIKA_TOKEN", ""), api_base=_env("RUBIKA_API_BASE", d.api_base), data_dir=data,
            log_level=_env("RCB_LOG_LEVEL", d.log_level).upper(), log_json=_env("RCB_LOG_JSON", d.log_json, bool),
            mode=_env("RCB_MODE", d.mode).lower(), poll_interval=_env("RCB_POLL_INTERVAL", d.poll_interval, float, 0.2, 60),
            drop_pending=_env("RCB_DROP_PENDING", d.drop_pending, bool),
            max_reply_age=_env("RCB_MAX_REPLY_AGE", d.max_reply_age, float, 10, 86400),
            webhook_url=_env("RCB_WEBHOOK_URL", ""), webhook_host=_env("RCB_WEBHOOK_HOST", d.webhook_host),
            webhook_port=_env("RCB_WEBHOOK_PORT", d.webhook_port, int, 1, 65535), webhook_secret=_env("RCB_WEBHOOK_SECRET", ""),
            bot_names=names, participation=_env("RCB_PARTICIPATION", d.participation).lower(),
            group_cooldown=_env("RCB_GROUP_COOLDOWN", d.group_cooldown, float, 0, 86400),
            followup_window=_env("RCB_FOLLOWUP_WINDOW", d.followup_window, float, 0, 3600),
            batch_window=_env("RCB_BATCH_WINDOW", d.batch_window, float, 0, 10),
            batch_max_wait=_env("RCB_BATCH_MAX_WAIT", d.batch_max_wait, float, 0, 30),
            batch_max_messages=_env("RCB_BATCH_MAX_MESSAGES", d.batch_max_messages, int, 1, 50),
            concurrency=_env("RCB_CONCURRENCY", d.concurrency, int, 1, 64),
            response_timeout=_env("RCB_RESPONSE_TIMEOUT", d.response_timeout, float, 2, 300),
            humor=_env("RCB_HUMOR", d.humor, float, 0, 1), emoji=_env("RCB_EMOJI", d.emoji, float, 0, 1),
            warmth=_env("RCB_WARMTH", d.warmth, float, 0, 1), use_first_name=_env("RCB_USE_FIRST_NAME", d.use_first_name, bool),
            send_attempts=_env("RCB_SEND_ATTEMPTS", d.send_attempts, int, 1, 20),
            seed=_env("RCB_SEED", d.seed, int),
            history_messages=_env("RCB_HISTORY_MESSAGES", d.history_messages, int, 10, 10000),
            history_days=_env("RCB_HISTORY_DAYS", d.history_days, int, 1, 365),
            memory_days=_env("RCB_MEMORY_DAYS", d.memory_days, int, 1, 3650),
            max_memories=_env("RCB_MAX_MEMORIES", d.max_memories, int, 5, 1000),
            learn_groups=_env("RCB_LEARN_GROUPS", d.learn_groups, bool), member_profiles=_env("RCB_MEMBER_PROFILES", d.member_profiles, bool),
            project_followups=_env("RCB_PROJECT_FOLLOWUPS", d.project_followups, bool),
            profile_days=_env("RCB_PROFILE_DAYS", d.profile_days, int, 3, 90), profile_half_life=_env("RCB_PROFILE_HALF_LIFE", d.profile_half_life, float, 1, 365),
            profile_preliminary=_numbers("RCB_PROFILE_PRELIMINARY", d.profile_preliminary), profile_stable=_numbers("RCB_PROFILE_STABLE", d.profile_stable),
            behavior_weights=_weights("RCB_BEHAVIOR_WEIGHTS"), backup=_env("RCB_BACKUP", d.backup, bool),
            max_input_chars=_env("RCB_MAX_INPUT_CHARS", d.max_input_chars, int, 100, 20000),
            flood_messages=_env("RCB_FLOOD_MESSAGES", d.flood_messages, int, 2, 1000),
            flood_seconds=_env("RCB_FLOOD_SECONDS", d.flood_seconds, float, 1, 600),
            engine=EngineConfig(
                db_path=str(data / "knowledge.db"), approvals_path=str(data / "plugins.json"),
                max_segments=_env("RCB_MAX_INTENTS", e.max_segments, int, 1, 100),
                web_enabled=_env("RCB_WEB_SEARCH", e.web_enabled, bool), providers=providers,
                time_budget=_env("RCB_SEARCH_BUDGET", e.time_budget, float, 5, 120),
                max_rounds=_env("RCB_SEARCH_ROUNDS", e.max_rounds, int, 1, 10),
                http_timeout=_env("RCB_HTTP_TIMEOUT", e.http_timeout, float, 1, 60)))
