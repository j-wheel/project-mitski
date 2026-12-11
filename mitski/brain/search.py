import asyncio
import html
import re
import time
from collections import deque

from mitski.chat.messages import clean, short_name
from mitski.core import logs, pages, webproxy
from mitski.core.collections import BoundedDict, window_count
from mitski.core.component import Component
from mitski.core.safefetch import get_all
from mitski.core.text import cut
from mitski.core.texts import say
from mitski.llm import gpu
from mitski.memory.embeddings import cosine

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

log = logs.get("search")

PROVIDERS = ("ddg", "searxng", "brave", "google")
LOOKUP_HINT = re.compile(
    r"\?|\b(what|whats|who|whos|when|where|which|how (much|many|long|old)|did|does|is there|google|look (it|that) up|"
    r"search|news|latest|newest|update|patch|release|score|won|price|cost|weather|wiki)\b",
    re.I,
)
SEARCH_DECIDE = {
    "type": "object",
    "properties": {"search": {"type": "boolean"}, "query": {"type": "string", "maxLength": 100}},
    "required": ["search", "query"],
    "additionalProperties": False,
}
SEARCH_ANSWER = {
    "type": "object",
    "properties": {"found": {"type": "boolean"}, "answer": {"type": "string", "maxLength": 400}},
    "required": ["found", "answer"],
    "additionalProperties": False,
}
CACHE_SEC = 600
PAGES_READ = 3
PASSAGES_PER_PAGE = 40
PASSAGES = 4
PASSAGE_CHARS = 500
PAGES_CHARS = 2200
PAGES_WAIT_SEC = 5


SAFE_SEARCH = {
    "strict": {"ddg": "on", "searxng": 2, "brave": "strict", "google": "active"},
    "moderate": {"ddg": "moderate", "searxng": 1, "brave": "moderate", "google": "active"},
    "off": {"ddg": "off", "searxng": 0, "brave": "off", "google": "off"},
}


def strip_html(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


DDG_IMAGE_TRIES = 3
DDG_RETRY_SEC = 1.5
NO_RESULTS = re.compile(r"no results found", re.I)


class WebSearch(Component):
    def __init__(self, app):
        super().__init__(app)
        self.times = deque()
        self.cache = BoundedDict(300)
        self.lookups = BoundedDict(500)
        self.urls = BoundedDict(300)
        self.provider = self._pick_provider()

    @property
    def searxng_url(self):
        return str(self.cfg.SEARXNG_URL or "").rstrip("/")

    @property
    def _searxng_http(self):
        return self.app.http if webproxy.is_local(self.searxng_url) else self.app.web

    def _ddgs(self):
        return DDGS(proxy=webproxy.for_ddgs(self.app.web_proxy))

    def _pick_provider(self):
        name = str(self.cfg.SEARCH_PROVIDER or "").strip().lower()
        problem = None
        if name and name not in PROVIDERS:
            problem = f"unknown SEARCH_PROVIDER {name!r}"
        elif name == "ddg" and DDGS is None:
            problem = "SEARCH_PROVIDER is ddg but the ddgs package isn't installed (pip install ddgs)"
        elif name == "brave" and not self.cfg.SEARCH_KEY:
            problem = "SEARCH_PROVIDER is brave but SEARCH_KEY is empty"
        elif name == "google" and not (self.cfg.SEARCH_KEY and self.cfg.SEARCH_CX):
            problem = "SEARCH_PROVIDER is google but SEARCH_KEY/SEARCH_CX are empty"
        if problem:
            log.warning("%s, searching is off", problem)
            return ""
        return name

    async def search(self, query):
        now = time.monotonic()
        key = query.lower()
        cached = self.cache.get(key)
        if cached and now - cached[0] < CACHE_SEC:
            return cached[1]
        if window_count(self.times, 3600, now) >= self.cfg.SEARCH_MAX_PER_HOUR:
            log.info("hourly search limit reached")
            return ""
        self.times.append(now)
        try:
            results = await self._fetch(query)
        except Exception:
            log.warning("%s search for %r failed", self.provider, query, exc_info=True)
            return ""
        rows = [f"- {cut(strip_html(t), 90)}: {cut(strip_html(s), 220)}" for t, s, _u in results if t or s]
        text = "\n".join(rows[:5])
        self.cache[key] = (now, text)
        self.urls[key] = [u for _t, _s, u in results if str(u or "").startswith(("http://", "https://"))][:5]
        return text

    async def read_pages(self, query):
        urls = self.urls.get(query.lower()) or []
        if not (self.cfg.SEARCH_READ_PAGES and urls):
            return ""
        chunks, sites = [], []
        for got in await get_all(self.app.fetcher, urls, PAGES_READ, PAGES_WAIT_SEC):
            if got is None:
                continue
            page = await asyncio.to_thread(pages.read, got)
            for p in pages.passages(page.text)[:PASSAGES_PER_PAGE]:
                chunks.append(p)
                sites.append(page.site)
        if not chunks:
            return ""
        order = await self._rank(query, chunks)
        picked, size = [], 0
        for i in order[:PASSAGES]:
            line = f"- ({sites[i]}) {cut(chunks[i], PASSAGE_CHARS)}"
            size += len(line)
            if size > PAGES_CHARS:
                break
            picked.append(line)
        return "\n".join(picked)

    async def _rank(self, query, chunks):
        memory = self.memory
        ranked = await memory.rerank.rank(query, chunks, top_n=PASSAGES) if memory.rerank.active else None
        if ranked:
            return [i for i, _score in ranked]
        q = await memory.embed.query(query) if memory.embed.active else None
        vs = await memory.embed.vectors(chunks) if q is not None else None
        if vs:
            return sorted(range(len(chunks)), key=lambda i: -cosine(q, vs[i]))
        return [i for i, _score in pages.keyword_rank(query, chunks)]

    async def _fetch(self, query):
        if self.provider == "ddg":
            return await self._ddg(query)
        if self.provider == "searxng":
            params = {"q": query, "format": "json"}
            async with self._searxng_http.get(f"{self.searxng_url}/search", params=params) as r:
                r.raise_for_status()
                rows = (await r.json()).get("results") or []
            return [(r.get("title", ""), r.get("content", ""), r.get("url", "")) for r in rows[:5]]
        if self.provider == "brave":
            headers = {"X-Subscription-Token": self.cfg.SEARCH_KEY, "Accept": "application/json"}
            url = "https://api.search.brave.com/res/v1/web/search"
            async with self.app.web.get(url, params={"q": query, "count": 5}, headers=headers) as r:
                r.raise_for_status()
                rows = ((await r.json()).get("web") or {}).get("results") or []
            return [(r.get("title", ""), r.get("description", ""), r.get("url", "")) for r in rows[:5]]
        if self.provider == "google":
            params = {"key": self.cfg.SEARCH_KEY, "cx": self.cfg.SEARCH_CX, "q": query, "num": 5}
            async with self.app.web.get("https://www.googleapis.com/customsearch/v1", params=params) as r:
                r.raise_for_status()
                rows = (await r.json()).get("items") or []
            return [(r.get("title", ""), r.get("snippet", ""), r.get("link", "")) for r in rows[:5]]
        return []

    async def images(self, query, n=40, level="strict"):
        if not self.provider:
            log.info("no SEARCH_PROVIDER, can't search for images")
            return []
        level = level if level in SAFE_SEARCH else "strict"
        try:
            rows = await self._image_rows(query, n, level)
        except Exception:
            log.warning("%s image search for %r failed", self.provider, query, exc_info=True)
            return []
        return [r for r in rows if r.get("url")]

    async def _image_rows(self, query, n, level="strict"):
        safe = SAFE_SEARCH[level]
        if self.provider == "ddg":
            rows = await self._ddg_images(query, safe["ddg"], n)
            return [
                {
                    "url": r.get("image"),
                    "page": r.get("url"),
                    "title": r.get("title", ""),
                    "width": r.get("width"),
                    "height": r.get("height"),
                }
                for r in rows or []
            ]
        if self.provider == "searxng":
            params = {"q": query, "format": "json", "categories": "images", "safesearch": safe["searxng"]}
            async with self._searxng_http.get(f"{self.searxng_url}/search", params=params) as r:
                r.raise_for_status()
                rows = (await r.json()).get("results") or []
            return [{"url": r.get("img_src"), "page": r.get("url"), "title": r.get("title", "")} for r in rows[:n]]
        if self.provider == "brave":
            headers = {"X-Subscription-Token": self.cfg.SEARCH_KEY, "Accept": "application/json"}
            url = "https://api.search.brave.com/res/v1/images/search"
            params = {"q": query, "count": min(n, 100), "safesearch": safe["brave"]}
            async with self.app.web.get(url, params=params, headers=headers) as r:
                r.raise_for_status()
                rows = (await r.json()).get("results") or []
            return [
                {"url": (r.get("properties") or {}).get("url"), "page": r.get("url"), "title": r.get("title", "")}
                for r in rows
            ]
        if self.provider == "google":
            out = []
            for start in (1, 11, 21):
                params = {
                    "key": self.cfg.SEARCH_KEY,
                    "cx": self.cfg.SEARCH_CX,
                    "q": query,
                    "searchType": "image",
                    "safe": safe["google"],
                    "num": 10,
                    "start": start,
                }
                async with self.app.web.get("https://www.googleapis.com/customsearch/v1", params=params) as r:
                    r.raise_for_status()
                    rows = (await r.json()).get("items") or []
                out += [
                    {
                        "url": r.get("link"),
                        "page": (r.get("image") or {}).get("contextLink"),
                        "title": r.get("title", ""),
                        "width": (r.get("image") or {}).get("width"),
                        "height": (r.get("image") or {}).get("height"),
                    }
                    for r in rows
                ]
                if len(rows) < 10 or len(out) >= n:
                    break
            return out
        return []

    async def _ddg_images(self, query, safe, n):
        failure = None
        for attempt in range(DDG_IMAGE_TRIES):
            if attempt:
                await asyncio.sleep(DDG_RETRY_SEC * attempt)
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(lambda: self._ddgs().images(query, safesearch=safe, max_results=n)), 30
                )
            except Exception as e:
                if NO_RESULTS.search(str(e)):
                    return []
                failure = e
        log.warning("ddg image search for %r failed %d times: %s", query, DDG_IMAGE_TRIES, cut(str(failure), 200))
        return []

    async def _ddg(self, query):
        failure = None
        for backend in ({}, {"backend": "auto"}, {"backend": "lite"}, {"backend": "html"}):
            try:
                rows = await asyncio.wait_for(
                    asyncio.to_thread(lambda kw=backend: self._ddgs().text(query, max_results=5, **kw)), 20
                )
            except TypeError:
                continue
            except Exception as e:
                failure = e
                continue
            if rows:
                return [(r.get("title", ""), r.get("body", ""), r.get("href", "")) for r in rows]
        if failure is not None:
            log.warning("ddg search failed: %r", failure)
        return []

    @gpu.as_job("search")
    async def answer(self, query, said, name):
        found = await self.search(query)
        log.info("%r -> %d results", query, len(found.splitlines()))
        if not found:
            return ""
        read = await self.read_pages(query)
        if read:
            log.info("%r: read %d passages from the pages", query, len(read.splitlines()))
            found += "\n\n" + say("search.from_the_pages") + "\n" + read
        today = self.app.clock.now().strftime("%A %Y-%m-%d")
        her = short_name(self.me)
        summary = await self.app.helper.ask_json(
            say("search.read_results_system", her=her),
            say("search.read_results", name=name, said=cut(said, 300), query=query, today=today, found=found, her=her),
            SEARCH_ANSWER,
            320,
        )
        answer = cut(str((summary or {}).get("answer") or "").strip(), 400)
        self.app.tasks.spawn(
            self.app.relay.post(
                f"**googled** `{query}`\n**answer:** {answer or '(nothing clear)'}\n-# {cut(found, 1200)}"
            ),
            name="relay-search",
        )
        if summary and summary.get("found") and answer:
            return say("search.found", query=query, answer=answer)
        return say("search.not_found", query=query)

    async def quick_lookup(self, target, msgs):
        if not self.provider or target is None or target.author.id == self.me.id:
            return ""
        if target.id in self.lookups:
            return self.lookups[target.id]
        result = ""
        text = clean(self.messages.with_mentions(target))
        if len(text) >= 8 and LOOKUP_HINT.search(text):
            result = await self._decide_and_answer(target, msgs, text)
        self.lookups[target.id] = result
        return result

    @gpu.as_job("search")
    async def _decide_and_answer(self, target, msgs, text):
        her = short_name(self.me)
        name = self.messages.call(target.author)
        today = self.app.clock.now().strftime("%A %Y-%m-%d")
        recent = "\n".join(f"{self.messages.call(m.author)}: {cut(self.messages.text(m), 200)}" for m in msgs[-6:])
        decide = await self.app.helper.ask_json(
            say("search.decide_system", her=her, today=today),
            say("search.decide", recent=recent, name=name, text=cut(text, 300)),
            SEARCH_DECIDE,
            80,
        )
        if decide is None:
            log.info("the helper model didn't answer, skipping the search")
            return ""
        query = str(decide.get("query") or "").strip(" \"'`.")
        if not decide.get("search") or not 3 <= len(query) <= 100:
            return ""
        return await self.answer(query, text, name)
