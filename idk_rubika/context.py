from typing import Any, Dict, TYPE_CHECKING


if TYPE_CHECKING:
    from .bot import RubikaBot
    from .models import InlineMessage, Update


class Context:
    from .models import Update

    def __init__(self, bot: "RubikaBot", update: Update):
        self.bot = bot
        self.update = update
        self.user_data: Dict[str, Any] = {}
        self.chat_data: Dict[str, Any] = {}


class InlineContext:
    """Context handed to InlineKeypad (glass button) click handlers."""

    def __init__(self, bot: "RubikaBot", inline_message: "InlineMessage"):
        self.bot = bot
        self.inline_message = inline_message
        self.update = inline_message
        self.user_data: Dict[str, Any] = {}
        self.chat_data: Dict[str, Any] = {}