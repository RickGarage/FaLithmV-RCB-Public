"""FaLithmV - هسته‌ی Algorithm(n) برای زبان فارسی (فقط کتابخانه‌ی استاندارد پایتون)."""
from .config import Config
from .base import BaseAlgorithm, Result, Context
from .core import FaLithmV, VERSION as __version__

__all__ = ["FaLithmV", "BaseAlgorithm", "Result", "Context", "Config", "__version__"]
