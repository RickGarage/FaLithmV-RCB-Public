"""Helpers to turn models/enums into JSON-serializable Python objects."""

from enum import Enum
from typing import Any

_PRIMITIVES = (str, int, float, bool)


def to_jsonable(value: Any) -> Any:
    """Recursively convert models, enums, dicts and lists into JSON-safe data.

    Model objects are converted through ``to_dict()`` when available, otherwise
    through ``__dict__`` (skipping the bot reference and the raw ``data`` copy).
    """
    if isinstance(value, Enum):
        return value.value
    if value is None or isinstance(value, _PRIMITIVES):
        return value
    if isinstance(value, dict):
        return {key: to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]

    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_jsonable(to_dict())

    if hasattr(value, "__dict__"):
        return {
            key: to_jsonable(item)
            for key, item in value.__dict__.items()
            if key not in ("bot", "data")
            and not key.startswith("_")
            and item is not None
        }

    return value