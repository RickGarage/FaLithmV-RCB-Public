"""Rubika identifier rules. The first letter of a chat_id decides what kind of chat it is.

    g...  group      b...  private chat      c...  channel      u...  a sender_id (never a chat_id)
A private chat_id is only ever *observed*; nothing in this project derives one from a sender_id.
"""
from enum import Enum


class ChatKind(str, Enum):
    GROUP = "group"
    PRIVATE = "private"
    CHANNEL = "channel"
    UNKNOWN = "unknown"


_KIND = {"g": ChatKind.GROUP, "b": ChatKind.PRIVATE, "c": ChatKind.CHANNEL}


def chat_kind(chat_id) -> ChatKind:
    return _KIND.get(chat_id[:1], ChatKind.UNKNOWN) if isinstance(chat_id, str) and chat_id else ChatKind.UNKNOWN
