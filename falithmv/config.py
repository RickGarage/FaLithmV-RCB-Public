from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    db_path: str = str(ROOT / "falithmv.db")
    algorithms_dir: str = str(ROOT / "algorithm")

    # --- رفتار جستجو ---
    time_budget: float = 25.0          # حداکثر ثانیه برای هر بخش از ورودی
    max_rounds: int = 4                # حداکثر دورهای جستجوی مجدد تا رسیدن به جواب مطمئن
    confidence_threshold: float = 0.6  # زیر این مقدار «جواب» محسوب نمی‌شود
    pages_per_round: int = 3           # تعداد صفحه‌ای که هر دور خوانده می‌شود
    http_timeout: float = 4.0          # سایت‌های مرده نباید کل بودجه را بخورند
    provider_timeout: float = 3.5      # جستجو حداکثر اینقدر طول می‌کشد؛ هر ارائه‌دهنده‌ای
                                        # که تا این موقع نرسیده کنار گذاشته می‌شود (معمولاً بینگ)
    wiki_timeout: float = 6.0          # ویکی‌پدیا مهلتِ بیشتری دارد (بهترین منبع است و معمولاً سریع)
    search_ttl: int = 1800             # کش نتایج جستجو (ثانیه)؛ پرسشِ تکراری صفر شبکه می‌زند
    fast_paths: bool = True            # دور اول فقط ویکی‌پدیا + خروج زودهنگام قبل از خواندن صفحه‌ها
    max_chunks_per_page: int = 120
    providers: tuple = ("wikipedia", "duckduckgo", "bing")
    save_snippets: bool = True

    # --- خروجی ---
    persian_digits: bool = True
    cache_ttl_days: int = 30
    user_agent: str = ("Mozilla/5.0 (X11; Linux x86_64; rv:125.0) "
                       "Gecko/20100101 Firefox/125.0 FaLithmV/0.1")
