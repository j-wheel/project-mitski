import asyncio
import re
import time
from collections import deque
from urllib.parse import urlsplit

from mitski.core import logs, pages
from mitski.core.collections import BoundedDict, window_count
from mitski.core.component import Component
from mitski.core.safefetch import Refused, unsafe
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("links")

URL = re.compile(r"https?://[^\s<>|`\"']+", re.I)
# links other parts of her already handle: discord itself, gifs, youtube, and pictures (vision)
ELSEWHERE = re.compile(
    r"(?:^|\.)(?:discord(?:app)?\.(?:com|gg|net)|discord\.media|tenor\.com|giphy\.com|youtube\.com|youtu\.be|"
    r"youtube-nocookie\.com)$",
    re.I,
)
MUSIC = re.compile(r"(?:^|\.)(?:open\.spotify\.com|music\.apple\.com)$", re.I)
TEXT_KEPT = 6000
SUMMARY_TOKENS = 220
WAIT_SEC = 8
SHOWN = 2


def urls_in(text):
    out = []
    for u in URL.findall(text or ""):
        u = u.rstrip(".,!?;:)]}>*_~")
        if u not in out:
            out.append(u)
    return out


def host_of(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


class LinkReader(Component):
    def __init__(self, app):
        super().__init__(app)
        self.cache = BoundedDict(300)
        self.loading = {}
        self.times = deque()

    @property
    def on(self):
        return bool(self.cfg.READ_LINKS)

    def mine(self, url):
        host = host_of(url)
        if not host or ELSEWHERE.search(host):
            return False
        return not (MUSIC.search(host) and self.app.music.on)

    def links(self, text):
        return [u for u in urls_in(text) if self.mine(u)]

    def tag(self, url):
        info = self.cache.get(url)
        if not info or not info.get("title"):
            return ""
        return f"[link: {cut(info['title'], 80)} ({info['site']})]"

    async def info(self, url, wait=WAIT_SEC):
        if url in self.cache:
            return self.cache[url]
        task = self.loading.get(url)
        if task is None:
            if window_count(self.times, 3600, time.monotonic()) >= self.cfg.READ_LINKS_PER_HOUR:
                return None
            self.times.append(time.monotonic())
            task = self.app.tasks.spawn(self._load(url), name=f"read-link-{host_of(url)}")
            self.loading[url] = task
            task.add_done_callback(lambda _t: self.loading.pop(url, None))
        try:
            return await asyncio.wait_for(asyncio.shield(task), wait)
        except TimeoutError:
            return None

    async def _load(self, url):
        info = {"url": url, "site": host_of(url).removeprefix("www."), "title": "", "desc": "", "summary": None}
        why = unsafe(url, self.app.fetcher.local_ok)
        if why:
            info.update(refused=why, unsafe=True)
        else:
            try:
                got = await self.app.fetcher.get(url)
                page = await asyncio.to_thread(pages.read, got)
                info.update(
                    site=page.site or info["site"],
                    title=cut(page.title, 150),
                    desc=cut(page.description, 300),
                    text=page.text[:TEXT_KEPT],
                )
            except Refused as e:
                info.update(refused=str(e), unsafe=e.unsafe)
            except Exception:
                log.warning("reading %s failed", url, exc_info=True)
                info.update(refused="it didn't load", unsafe=False)
        if info.get("refused"):
            log.info("didn't read %s: %s", url, info["refused"])
        else:
            log.info("read %s: %s", url, info["title"] or "(no title)")
        self.cache[url] = info
        return info

    @gpu.as_job("links")
    async def summary(self, info):
        if info.get("summary") is None and info.get("text"):
            info["summary"] = ""
            said = await self.app.helper.ask_text(
                wording("media.link_system"),
                say("media.link_page", title=info["title"] or "(none)", site=info["site"], text=info["text"]),
                SUMMARY_TOKENS,
            )
            info["summary"] = cut(said or "", 500)
            info.pop("text", None)
        return info.get("summary") or ""

    def _shared(self, msgs):
        found = []
        for m in reversed(list(msgs)[-6:]):
            if self.me is not None and m.author.id == self.me.id:
                continue
            for u in self.links(m.content):
                if u not in (x for _m, x in found):
                    found.append((m, u))
        return found[:SHOWN]

    async def prefetch(self, msgs):
        if not self.on:
            return
        for _m, u in self._shared(msgs):
            await self.info(u, wait=0.05)

    async def notes(self, msgs):
        if not self.on:
            return ""
        out = []
        for i, (m, u) in enumerate(self._shared(msgs)):
            info = await self.info(u)
            who = self.messages.call(m.author)
            if info is None:
                continue
            if info.get("refused"):
                parts = {"who": who, "site": info["site"], "why": info["refused"]}
                out.append(
                    say("media.link_unsafe", **parts) if info.get("unsafe") else say("media.link_failed", **parts)
                )
                continue
            line = say("media.link_shared", who=who, title=info["title"] or info["site"], site=info["site"])
            summary = await self.summary(info) if i == 0 else ""
            if summary:
                line += " " + say("media.link_read", summary=summary)
            elif info.get("desc"):
                line += " " + say("media.link_description", description=info["desc"])
            out.append(line)
        return "\n".join(out)
