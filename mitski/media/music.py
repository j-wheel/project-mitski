import asyncio
import html
import re

import aiohttp

from mitski.chat.patterns import YT_URL
from mitski.core import logs, pages
from mitski.core.collections import BoundedDict
from mitski.core.component import Component
from mitski.core.safefetch import Refused
from mitski.core.text import cut, squash
from mitski.core.texts import say

log = logs.get("music")

SPOTIFY = re.compile(r"https?://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?track/([A-Za-z0-9]{10,40})", re.I)
APPLE = re.compile(r"https?://music\.apple\.com/[a-z]{2}/(?:album|song)/[^\s<>|`\"']+", re.I)
SPOTIFY_TITLE = re.compile(r"^(.+?) - song(?: and lyrics)? by (.+?) \| Spotify$", re.I)
APPLE_TITLE = re.compile(r"^(.+?) by (.+?) on Apple Music$", re.I)
# "artist - song (official video)" on youtube
YT_SONG = re.compile(r"^(.+?)\s+[-–—]\s+(.+?)$")
YT_EXTRA = re.compile(
    r"\s*[(\[](?:official|lyric|lyrics|audio|music video|video|visualizer|mv|hd|4k|remaster)[^)\]]*[)\]]", re.I
)
YT_MUSICY = re.compile(r"official|lyric|audio|visuali[sz]er|\bmv\b|music video", re.I)
API_TIMEOUT = aiohttp.ClientTimeout(total=8)
LYRICS_CHARS = 1500
TAGS = 6
SHOWN = 2
WAIT_SEC = 8


def song_from_page_title(title):
    for pattern in (SPOTIFY_TITLE, APPLE_TITLE):
        m = pattern.match(title.strip())
        if m:
            return m.group(2).strip(), m.group(1).strip()
    return None


def song_from_youtube(title, author):
    title, author = (title or "").strip(), (author or "").strip()
    if author.endswith(" - Topic") and title:
        return author[: -len(" - Topic")].strip(), YT_EXTRA.sub("", title).strip()
    m = YT_SONG.match(title)
    if m and (YT_MUSICY.search(title) or "vevo" in author.lower()):
        return m.group(1).strip(), YT_EXTRA.sub("", m.group(2)).strip(" \"'")
    return None


class Music(Component):
    def __init__(self, app):
        super().__init__(app)
        self.songs = BoundedDict(300)
        self.links = BoundedDict(300)
        self.loading = {}

    @property
    def on(self):
        return bool(self.cfg.MUSIC_INFO)

    async def _json(self, url, params):
        try:
            async with self.app.http.get(url, params=params, timeout=API_TIMEOUT) as r:
                return await r.json(content_type=None) if r.status == 200 else None
        except (aiohttp.ClientError, TimeoutError, ValueError) as e:
            log.info("%s failed: %r", url, e)
            return None

    # which song a spotify or apple music link is, from the page's title (read like any other link, safely)
    async def song_of(self, url):
        if url in self.links:
            return self.links[url]
        song = None
        try:
            page = pages.read(await self.app.fetcher.get(url))
            song = song_from_page_title(page.title)
            if song is None and " · " in page.description:
                song = (page.description.split(" · ")[0].strip(), page.title.strip())
        except Refused as e:
            log.info("couldn't read %s: %s", url, e)
        self.links[url] = song
        return song

    async def lyrics(self, artist, title):
        rows = await self._json("https://lrclib.net/api/search", {"track_name": title, "artist_name": artist})
        for row in rows if isinstance(rows, list) else []:
            if row.get("instrumental"):
                return "(instrumental)"
            if row.get("plainLyrics"):
                return row["plainLyrics"]
        return ""

    async def lastfm(self, artist, title):
        key = str(self.cfg.LASTFM_KEY or "").strip()
        if not key:
            return {}
        params = {"method": "track.getInfo", "api_key": key, "artist": artist, "track": title}
        data = await self._json("https://ws.audioscrobbler.com/2.0/", {**params, "autocorrect": 1, "format": "json"})
        track = (data or {}).get("track") or {}
        tags = [t.get("name", "") for t in ((track.get("toptags") or {}).get("tag") or [])][:TAGS]
        wiki = re.sub(r"<a [^>]*>.*?</a>", "", ((track.get("wiki") or {}).get("summary") or ""), flags=re.S)
        return {
            "tags": [t.lower() for t in tags if t],
            "about": cut(squash(html.unescape(re.sub(r"<[^>]+>", "", wiki))), 300),
            "album": ((track.get("album") or {}).get("title") or ""),
        }

    async def deezer(self, artist, title):
        found = await self._json(
            "https://api.deezer.com/search", {"q": f'artist:"{artist}" track:"{title}"', "limit": 1}
        )
        rows = (found or {}).get("data") or []
        if not rows:
            return {}
        track = await self._json(f"https://api.deezer.com/track/{int(rows[0]['id'])}", None) or {}
        return {
            "bpm": round(float(track.get("bpm") or 0)),
            "year": str(track.get("release_date") or "")[:4],
            "album": ((track.get("album") or rows[0].get("album") or {}).get("title") or ""),
        }

    async def about(self, artist, title):
        key = f"{artist.lower()}|{title.lower()}"
        if key in self.songs:
            return self.songs[key]
        task = self.loading.get(key)
        if task is None:
            task = self.app.tasks.spawn(self._about(key, artist, title), name="song-info")
            self.loading[key] = task
            task.add_done_callback(lambda _t: self.loading.pop(key, None))
        try:
            return await asyncio.wait_for(asyncio.shield(task), WAIT_SEC)
        except TimeoutError:
            return None

    async def _about(self, key, artist, title):
        lyrics, fm, dz = await asyncio.gather(
            self.lyrics(artist, title), self.lastfm(artist, title), self.deezer(artist, title), return_exceptions=True
        )
        info = {
            "artist": artist,
            "title": title,
            "lyrics": "",
            "tags": [],
            "about": "",
            "album": "",
            "year": "",
            "bpm": 0,
        }
        for part in (dz, fm):
            if isinstance(part, dict):
                info.update({k: v for k, v in part.items() if v})
        if isinstance(lyrics, str):
            info["lyrics"] = lyrics
        log.info(
            "%s - %s: %s, %d bpm, %s lyrics",
            artist,
            title,
            ", ".join(info["tags"]) or "no tags",
            info["bpm"],
            "with" if info["lyrics"] else "no",
        )
        self.songs[key] = info
        return info

    async def _shared(self, msgs):
        found = []
        for m in reversed(list(msgs)[-6:]):
            if self.me is not None and m.author.id == self.me.id:
                continue
            for url in [u.group(0) for u in SPOTIFY.finditer(m.content)] + APPLE.findall(m.content):
                song = await self.song_of(url)
                if song:
                    found.append((m, song))
            for vid in YT_URL.findall(m.content):
                info = self.app.youtube.cache.get(vid) or {}
                song = song_from_youtube(info.get("title"), info.get("author"))
                if song:
                    found.append((m, song))
        out, seen = [], set()
        for m, song in found:
            key = (song[0].lower(), song[1].lower())
            if key not in seen:
                seen.add(key)
                out.append((m, song))
        return out[:SHOWN]

    async def prefetch(self, msgs):
        if not self.on:
            return
        for m in list(msgs)[-6:]:
            for u in SPOTIFY.finditer(m.content):
                self.app.tasks.spawn(self.song_of(u.group(0)), name="song-link")

    async def notes(self, msgs):
        if not self.on:
            return ""
        out = []
        for m, (artist, title) in await self._shared(msgs):
            info = await self.about(artist, title)
            if info is None:
                continue
            who = self.messages.call(m.author)
            facts = [p for p in (info["album"], info["year"]) if p]
            line = say("media.song_shared", who=who, title=title, artist=artist)
            if facts:
                line += " " + say("media.song_from", album=" · ".join(facts))
            if info["tags"]:
                line += " " + say("media.song_tags", tags=", ".join(info["tags"]))
            if info["bpm"]:
                line += " " + say("media.song_bpm", bpm=info["bpm"])
            if info["about"]:
                line += " " + say("media.song_about", about=info["about"])
            if info["lyrics"]:
                line += "\n" + say("media.song_lyrics", lyrics=cut(info["lyrics"].strip(), LYRICS_CHARS))
            out.append(line)
        return "\n".join(out)
