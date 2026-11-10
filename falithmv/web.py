# -*- coding: utf-8 -*-
"""جستجو و خواندن وب فقط با کتابخانه‌ی استاندارد (urllib). ارائه‌دهنده‌ها قابل افزودن‌اند."""
import base64
import html as htmllib
import http.client
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor, wait
from html.parser import HTMLParser

MAX_BYTES = 1_500_000
SKIP_DOMAINS = ("youtube.com", "youtu.be", "aparat.com", "instagram.com", "twitter.com",
                "x.com", "facebook.com", "t.me", "tiktok.com", "pinterest.com",
                "en.wikipedia.org", "en.m.wikipedia.org")   # متنِ انگلیسی برای ما به‌درد نمی‌خورد
SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".rar", ".mp4", ".mp3", ".docx", ".xlsx")
WIKI_TTL = 1800            # مقاله‌ی ویکی را دوباره نگیریم (429 نمی‌گیریم)
WIKI_UA = "FaLithmV/0.1 (Persian algorithm core; research use)"


def domain_of(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.lower().replace("www.", "")


def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


class _Extractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form",
            "svg", "button", "select", "iframe", "template"}
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "blockquote", "td", "dd", "dt", "figcaption",
             "div", "section", "article", "br", "tr", "ul", "ol", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.buf = []
        self.paras = []
        self.title = ""
        self._in_title = False

    def _flush(self):
        t = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if t:
            self.paras.append(t)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCK:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.buf.append(data)

    def close(self):
        super().close()
        self._flush()


def extract_page(html_text: str):
    p = _Extractor()
    try:
        p.feed(html_text)
        p.close()
    except Exception:
        pass
    return re.sub(r"\s+", " ", p.title).strip(), p.paras


# ---------------------------------------------------------------- DNS
_DNS = {}                                 # (میزبان، پورت) -> (انقضا، [(ip, خانواده), ...])
_DNS_LOCK = threading.Lock()
DNS_TTL = 600
WARM_HOSTS = ("fa.wikipedia.org", "html.duckduckgo.com", "www.bing.com")


def resolve(host: str, port: int = 443):
    """آدرس‌های میزبان با کش. DNS بینگ روی این شبکه ~۱۵ ثانیه طول می‌کشد
    (گولِ IPv6/AAAA را می‌خورد)؛ بدون کش، هر جستجو ۱۵ ثانیه معطلش می‌ماند."""
    key = (host, port)
    with _DNS_LOCK:
        hit = _DNS.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    seen, addrs = set(), []
    for fam, _t, _p, _c, sa in infos:
        if sa[0] not in seen:
            seen.add(sa[0])
            addrs.append((sa[0], fam))
    addrs.sort(key=lambda a: a[1] != socket.AF_INET)      # IPv4 اول (IPv6ِ این شبکه قطع است)
    with _DNS_LOCK:
        _DNS[key] = (time.time() + DNS_TTL, addrs)
    return addrs


class _HTTPSConnection(http.client.HTTPSConnection):
    """اتصالِ HTTPS با DNSِ کش‌شده و ترجیح IPv4."""

    def connect(self):
        if getattr(self, "_tunnel_host", None):
            return super().connect()
        port = self.port or 443
        err = None
        for ip, _fam in resolve(self.host, port):
            try:
                sock = socket.create_connection((ip, port), self.timeout, self.source_address)
                break
            except OSError as e:
                err = e
        else:
            raise err or OSError(f"cannot connect to {self.host}:{port}")
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req)


class WebClient:
    def __init__(self, cfg):
        self.cfg = cfg
        self.errors = []
        self._cache = {}
        self._wiki_page = {}                    # عنوان مقاله -> (انقضا، صفحه)
        self._wiki_search = {}                  # پرسش -> (انقضا، نتایج)
        self._wiki_lock = threading.Lock()      # درخواست‌های موازی به ویکی 429 می‌دهند
        self._search_cache = {}                 # (پرسش، ارائه‌دهنده‌ها) -> (انقضا، نتایج)
        self._cache_lock = threading.Lock()
        self._pools = {}                        # هر ارائه‌دهنده صفِ خودش را دارد
        self._pool_lock = threading.Lock()      # تا بینگِ کند الگوی دیگری را معطل نکند
        self.last_ms = {}                       # زمانِ آخرین فراخوانی هر ارائه‌دهنده (بنچمارک)
        self.providers = {"wikipedia": self._wikipedia, "duckduckgo": self._ddg, "bing": self._bing}
        self._opener = urllib.request.build_opener(_HTTPSHandler())
        # پیش‌گرمی DNS در پس‌زمینه تا اولین پرسش معطلِ ۱۵ ثانیه DNS بینگ نشود
        threading.Thread(target=self._warm, daemon=True, name="web-dns").start()

    def _warm(self):
        for host in WARM_HOSTS:
            try:
                resolve(host, 443)
            except Exception:
                pass

    def _pool_for(self, name):
        with self._pool_lock:
            pool = self._pools.get(name)
            if pool is None:
                pool = self._pools[name] = ThreadPoolExecutor(
                    max_workers=2, thread_name_prefix=f"web-{name}")
            return pool

    def register_provider(self, name, fn):
        """fn(query)->[{"title","url","snippet"}] ؛ مثلاً Google CSE / SerpAPI / SearXNG."""
        self.providers[name] = fn

    # ------------------------------------------------------------ HTTP
    def _wiki_get(self, url, timeout=None):
        """درخواست API ویکی‌پدیا با تکرار برای 429.
        قفل فقط دورِ خودِ درخواست HTTP است؛ خوابِ بین تلاش‌ها بیرون از قفل انجام می‌شود
        تا درخواست‌های موازیِ دیگر معطلِ خوابِ ما نشوند."""
        last = None
        for i in range(3):
            with self._wiki_lock:
                try:
                    return self.get_json(url, ua=WIKI_UA, timeout=timeout)
                except urllib.error.HTTPError as e:
                    if e.code not in (429, 503):
                        raise
                    last = e
            time.sleep(0.5 * (2 ** i))
        raise last

    def get(self, url, timeout=None, accept="text/html,application/xhtml+xml", ua=None):
        req = urllib.request.Request(url, headers={
            "User-Agent": ua or self.cfg.user_agent, "Accept": accept,
            "Accept-Language": "fa,fa-IR;q=0.9,en;q=0.4", "Accept-Encoding": "gzip, deflate"})
        with self._opener.open(req, timeout=timeout or self.cfg.http_timeout) as r:
            raw = r.read(MAX_BYTES)
            enc = (r.headers.get("Content-Encoding") or "").lower()
            charset = r.headers.get_content_charset()
        try:
            if "gzip" in enc:
                raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw)
            elif "deflate" in enc:
                raw = zlib.decompress(raw)
        except Exception:
            pass
        return raw, charset

    def get_text(self, url, **kw):
        raw, charset = self.get(url, **kw)
        if not charset:
            m = re.search(rb'charset=["\']?([\w-]+)', raw[:4000])
            charset = m.group(1).decode() if m else "utf-8"
        try:
            return raw.decode(charset, errors="replace")
        except LookupError:
            return raw.decode("utf-8", errors="replace")

    def get_json(self, url, **kw):
        return json.loads(self.get_text(url, accept="application/json", **kw))

    # ------------------------------------------------------------ جستجو
    def search(self, query, providers=None, timeout=None):
        """جستجو با مهلت: ارائه‌دهنده‌ای که تا timeout نرسیده کنار گذاشته می‌شود
        (معمولاً بینگِ کند) و نتایجِ رسیده همان لحظه برمی‌گردند."""
        names = [n for n in (providers or self.cfg.providers) if n in self.providers]
        if not names:
            return []
        key = (query, tuple(names))
        now = time.time()
        with self._cache_lock:
            hit = self._search_cache.get(key)
        if hit and hit[0] > now:
            self.last_ms = {n: 0.0 for n in names}
            return [dict(h) for h in hit[1]]

        snap = {n: None for n in names}          # زمانِ واقعی هر ارائه‌دهنده (بنچمارک)

        def run(name):
            t = time.perf_counter()
            try:
                hits = self.providers[name](query) or []
                for h in hits:
                    h["provider"] = name
            except Exception as e:  # شبکه / بلاک / تغییر ساختار صفحه
                self.errors.append(f"{name}: {type(e).__name__}: {e}")
                hits = []
            finally:
                snap[name] = round((time.perf_counter() - t) * 1000)
            return hits

        futs = {n: self._pool_for(n).submit(run, n) for n in names}
        limit = self.cfg.provider_timeout if timeout is None else timeout
        limits = {n: (self.cfg.wiki_timeout if n == "wikipedia" else limit) for n in names}
        _done, pending = wait(futs.values(), timeout=limit)
        # ویکی‌پدیا مهلتِ بیشتری دارد؛ آن را تا سقفش صبر می‌کنیم (بهترین منبع است)
        late = [f for n, f in futs.items() if not f.done() and limits[n] > limit]
        if late:
            wait(late, timeout=max(limits[n] for n, f in futs.items() if not f.done()) - limit)
        # اگر کمتر از دو ارائه‌دهنده رسیده، یک فرصتِ دیگر (شبکه‌ی کند نباید جواب را بگیرد)
        if sum(1 for n in names if snap.get(n) is not None) < min(2, len(futs)):
            still = [f for f in futs.values() if not f.done()]
            if still:
                wait(still, timeout=limit)
        self.last_ms = snap
        # نتیجه‌ی نهایی (حتی اگر دیر برسد) بعداً در کش می‌نشیند
        for f in futs.values():
            f.add_done_callback(lambda _f, key=key, futs=futs: self._remember(key, futs))
        arrived = [futs[n] for n in names
                   if snap.get(n) is not None and snap[n] <= limits[n] * 1000]
        return self._merge([f.result() for f in arrived])

    def _remember(self, key, futs):
        if not all(f.done() for f in futs.values()):
            return
        hits = self._merge([f.result() for f in futs.values()])
        with self._cache_lock:
            if len(self._search_cache) > 400:
                self._search_cache.clear()
            self._search_cache[key] = (time.time() + self.cfg.search_ttl, hits)

    @staticmethod
    def _merge(lists):
        merged, seen = [], set()
        for hits in lists:
            for h in hits:
                if h.get("url") and h["url"] not in seen:
                    seen.add(h["url"])
                    merged.append(h)
        return merged

    def _wikipedia(self, query):
        params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": query,
                  "gsrlimit": 4, "prop": "extracts|info", "exintro": 1, "explaintext": 1,
                  "exlimit": 4, "inprop": "url", "redirects": 1}
        now = time.time()
        hit = self._wiki_search.get(query)
        if hit and hit[0] > now:
            return [dict(h) for h in hit[1]]
        url = "https://fa.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        data = self._wiki_get(url)
        pages = sorted((data.get("query", {}).get("pages", {})).values(), key=lambda p: p.get("index", 99))
        out = [{"title": p.get("title", ""), "url": p.get("fullurl", ""),
                "snippet": p.get("extract", "")} for p in pages]
        if len(self._wiki_search) > 300:
            self._wiki_search.clear()
        self._wiki_search[query] = (now + WIKI_TTL, out)
        return [dict(h) for h in out]

    def wiki_article(self, title):
        key = re.sub(r"\s+", " ", (title or "").strip())
        now = time.time()
        hit = self._wiki_page.get(key)
        if hit and hit[0] > now:
            return hit[1]
        params = {"action": "query", "format": "json", "prop": "extracts|info", "explaintext": 1,
                  "titles": title, "redirects": 1, "inprop": "url"}
        url = "https://fa.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
        try:
            data = self._wiki_get(url, timeout=self.cfg.http_timeout + 2)
        except Exception as e:
            self.errors.append(f"wiki_article: {type(e).__name__}: {e}")
            return None
        for p in (data.get("query", {}).get("pages", {})).values():
            if "missing" in p or not p.get("extract"):
                continue
            paras = [x for x in p["extract"][:60000].split("\n") if x.strip() and not x.startswith("=")]
            page = {"url": p.get("fullurl", ""), "title": p.get("title", ""),
                    "domain": "fa.wikipedia.org", "paragraphs": paras}
            if len(self._wiki_page) > 300:
                self._wiki_page.clear()
            self._wiki_page[key] = (now + WIKI_TTL, page)
            return dict(page, paragraphs=list(page["paragraphs"]))
        return None

    def _ddg(self, query):
        page = self.get_text("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query}))
        links = list(re.finditer(r'<a\b[^>]*class="[^"]*result__a[^"]*"[^>]*>(.*?)</a>', page, re.S))
        snips = list(re.finditer(r'<a\b[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>', page, re.S))
        out = []
        for i, m in enumerate(links[:8]):
            tag = page[m.start():m.start() + 600]
            href = re.search(r'href="([^"]+)"', tag)
            if not href:
                continue
            url = htmllib.unescape(href.group(1))
            if "uddg=" in url:
                url = urllib.parse.unquote(re.search(r"uddg=([^&]+)", url).group(1))
            if url.startswith("//"):
                url = "https:" + url
            end = links[i + 1].start() if i + 1 < len(links) else len(page)
            sn = next((s for s in snips if m.end() <= s.start() < end), None)
            out.append({"title": strip_tags(m.group(1)), "url": url,
                        "snippet": strip_tags(sn.group(1)) if sn else ""})
        return out

    def _bing(self, query):
        # «cc=IR» باعث می‌شود بینگ نتیجه‌ی HTML برنگرداند؛ فقط setlang کافی است
        page = self.get_text("https://www.bing.com/search?" +
                             urllib.parse.urlencode({"q": query, "setlang": "fa"}))
        blocks = re.findall(r'<li class="b_algo"[^>]*>.*?</li>', page, re.S)
        if not blocks:                      # ساختار صفحه عوض شده (نسخه‌ی جاوااسکریپتی/تست A-B)
            blocks = re.findall(r'<h2[^>]*>.*?</h2>', page, re.S)
        if not blocks:
            if "b_results" not in page:
                raise RuntimeError("bing: نشانه‌ای از نتایج نبود (احتمالاً درخواست مسدود شد)")
            return []
        out = []
        for blk in blocks[:8]:
            a = (re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
                 or re.search(r'<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', blk, re.S))
            if not a:
                continue
            url = htmllib.unescape(a.group(1))
            if "bing.com/ck/a" in url:
                u = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("u", [""])[0]
                if u.startswith("a1"):
                    try:
                        b = u[2:] + "=" * (-len(u[2:]) % 4)
                        url = base64.urlsafe_b64decode(b).decode("utf-8", "ignore")
                    except Exception:
                        continue
            if not url.startswith("http"):
                continue
            p = re.search(r"<p[^>]*>(.*?)</p>", blk, re.S)
            out.append({"title": strip_tags(a.group(2)), "url": url,
                        "snippet": strip_tags(p.group(1)) if p else ""})
        return out

    # ------------------------------------------------------------ خواندن صفحه
    def fetchable(self, url: str) -> bool:
        d = domain_of(url)
        return (url.startswith("http") and not any(d.endswith(s) for s in SKIP_DOMAINS)
                and not url.lower().split("?")[0].endswith(SKIP_EXT))

    def fetch(self, url):
        if url in self._cache:
            return self._cache[url]
        try:
            title, paras = extract_page(self.get_text(url))
            res = {"url": url, "title": title, "domain": domain_of(url), "paragraphs": paras}
        except Exception as e:
            self.errors.append(f"fetch {domain_of(url)}: {type(e).__name__}: {e}")
            res = None
        self._cache[url] = res
        return res
