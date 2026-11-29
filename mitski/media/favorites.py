import base64
import random
import re
import time

from mitski.chat import guard
from mitski.chat.messages import short_name
from mitski.chat.policy import explicit
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu
from mitski.vision.items import GIF_LINK, gif_title

log = logs.get("favorites")

# discord keeps favourite gifs in the "frecency" user settings (settings-proto type 2), like the client does
FRECENCY = 2
IMAGE, VIDEO = 1, 2
REFRESH_SEC = 6 * 3600
SHOWN = 15
# reactions that mean she enjoyed it
LIKED = {"😂", "🤣", "😭", "💀", "❤", "❤️", "♥️", "🩷", "💕", "😍", "🥰", "🔥", "👏", "🫶"}


def _int(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


# the gif in a message, the way the client saves it: the link people see, the media behind it, its size
def gif_of(msg):
    for e in getattr(msg, "embeds", None) or []:
        page = getattr(e, "url", None) or ""
        if getattr(e, "type", "") != "gifv" and not gif_title(page):
            continue
        video, thumb = getattr(e, "video", None), getattr(e, "thumbnail", None)
        if video is not None and getattr(video, "url", None):
            return {
                "url": page or video.url,
                "src": video.url,
                "format": VIDEO,
                "width": _int(video.width),
                "height": _int(video.height),
            }
        media = getattr(e, "image", None) or thumb
        if media is not None and getattr(media, "url", None):
            return {
                "url": page or media.url,
                "src": media.url,
                "format": IMAGE,
                "width": _int(media.width),
                "height": _int(media.height),
            }
    for a in getattr(msg, "attachments", None) or []:
        name, kind = (a.filename or "").lower(), (getattr(a, "content_type", "") or "").lower()
        if kind == "image/gif" or name.endswith(".gif"):
            return {"url": a.url, "src": a.url, "format": IMAGE, "width": _int(a.width), "height": _int(a.height)}
    return None


class FavoriteGifs(Component):
    def __init__(self, app):
        super().__init__(app)
        self.notes_file = JsonFile(app.cfg.paths.data_file("favorite_gifs.json"), {"about": {}, "saved": []})
        self.notes = {"about": {}, "saved": []}
        self.gifs = {}
        self.version = None
        self.loaded_at = 0.0
        self.api = None

    @property
    def on(self):
        return bool(self.cfg.GIF_FAVORITES)

    def load(self):
        data = self.notes_file.load()
        self.notes = {"about": dict(data.get("about") or {}), "saved": list(data.get("saved") or [])}

    def _http(self):
        if self.api is not None:
            return self.api
        return getattr(getattr(self.app, "client", None), "http", None)

    async def refresh(self, force=False):
        http = self._http()
        if not self.on or http is None or (not force and time.time() - self.loaded_at < REFRESH_SEC):
            return self.gifs
        from discord_protos import FrecencyUserSettings

        try:
            data = await http.get_proto_settings(FRECENCY)
            settings = FrecencyUserSettings.FromString(base64.b64decode((data or {}).get("settings") or ""))
        except Exception:
            log.warning("couldn't read her favourite gifs", exc_info=True)
            return self.gifs
        self._take(settings)
        return self.gifs

    def _take(self, settings):
        self.version = settings.versions.data_version if settings.HasField("versions") else None
        self.gifs = {
            url: {"src": g.src, "format": int(g.format), "width": g.width, "height": g.height, "order": g.order}
            for url, g in settings.favorite_gifs.gifs.items()
        }
        self.loaded_at = time.time()

    def about(self, url):
        return self.notes["about"].get(url) or gif_title(url) or ""

    def _saved_today(self):
        return sum(1 for t in self.notes["saved"] if time.time() - t < 86400)

    def maybe_save(self, msg, why):
        if not self.on or msg is None or getattr(msg.author, "id", None) == getattr(self.me, "id", None):
            return
        if getattr(msg.channel, "is_nsfw", lambda: False)() or random.random() >= float(self.cfg.GIF_SAVE_CHANCE):
            return
        gif = gif_of(msg)
        if gif is None:
            return
        self.app.tasks.spawn(self.save(gif, msg, why), name=f"favorite-gif-{msg.id}")

    async def save(self, gif, msg=None, why=""):
        if self._saved_today() >= int(self.cfg.GIF_SAVES_PER_DAY):
            return False
        await self.refresh(force=True)
        http = self._http()
        if http is None or gif["url"] in self.gifs or len(self.gifs) >= int(self.cfg.GIF_FAVORITES_MAX):
            return False
        about = self._seen(msg) or gif_title(gif["url"])
        if about and explicit(about):
            return False
        from discord_protos import FrecencyUserSettings

        # the whole list goes back with the new one added, nothing of hers is ever dropped
        settings = FrecencyUserSettings()
        new = dict(gif, order=max((g["order"] for g in self.gifs.values()), default=0) + 1)
        for url, g in [*self.gifs.items(), (gif["url"], new)]:
            entry = settings.favorite_gifs.gifs[url]
            entry.format, entry.src, entry.width, entry.height, entry.order = (
                g["format"],
                g["src"],
                g["width"],
                g["height"],
                g["order"],
            )
        try:
            data = await http.edit_proto_settings(
                FRECENCY, base64.b64encode(settings.SerializeToString()).decode("ascii"), self.version
            )
            self._take(FrecencyUserSettings.FromString(base64.b64decode((data or {}).get("settings") or "")))
        except Exception:
            log.warning("couldn't save a gif to her favourites", exc_info=True)
            return False
        if about:
            self.notes["about"][gif["url"]] = cut(about, 160)
        self.notes["saved"] = [t for t in self.notes["saved"] if time.time() - t < 86400] + [time.time()]
        self.notes_file.save(self.notes)
        log.info("saved a gif to her favourites (%s): %s", why, about or gif["url"])
        await self.app.relay.post(f"**saved a gif** ({why}): {about or gif['url']}")
        return True

    def _seen(self, msg):
        vision = getattr(self.app, "vision", None)
        if msg is None or vision is None:
            return ""
        for it in vision.items(msg):
            if it.kind == "gif":
                return vision.cache.get(it.key, {}).get("tag") or it.hint or ""
        return ""

    def _usable(self):
        return [
            (url, g)
            for url, g in sorted(self.gifs.items(), key=lambda kv: -kv[1]["order"])
            if GIF_LINK.match(url) or g["src"]
        ]

    def _shortlist(self, said):
        words = set(re.findall(r"[a-z']{3,}", said.lower()))
        scored = []
        for url, g in self._usable():
            about = self.about(url)
            if about and explicit(about):
                continue
            overlap = len(words & set(re.findall(r"[a-z']{3,}", about.lower())))
            scored.append((overlap, random.random(), url, g, about))
        scored.sort(reverse=True)
        return [(url, g, about) for _o, _r, url, g, about in scored[:SHOWN]]

    @gpu.as_job("favorite gif")
    async def pick(self, lines, context=""):
        if not self.on:
            return None
        await self.refresh()
        said = " ".join(lines)
        options = self._shortlist(said)
        if not options:
            return None
        her = short_name(self.me) if self.me else "her"
        listing = "\n".join(
            f"{i}. {about or 'a gif (nothing known about it)'}" for i, (_u, _g, about) in enumerate(options, 1)
        )
        schema = {
            "type": "object",
            "properties": {"pick": {"type": "integer", "minimum": 0, "maximum": len(options)}},
            "required": ["pick"],
            "additionalProperties": False,
        }
        got = await self.app.helper.ask_json(
            wording("media.favorite_gif_system"),
            say("media.favorite_gif", her=her, chat=cut(context, 1200) or "-", said=cut(said, 300), listing=listing),
            schema,
            40,
        )
        n = (got or {}).get("pick")
        if not isinstance(n, int) or not 1 <= n <= len(options):
            return None
        url, g, about = options[n - 1]
        return {"link": url, "file": g["src"] or url, "title": about or "gif"}

    def laughed_at(self, lines):
        return bool(guard.JOKEY.search(" ".join(lines or [])))

    def report(self):
        if not self.on:
            return "favourite gifs: off"
        if not self.loaded_at:
            return "favourite gifs: not read yet"
        return f"favourite gifs: {len(self.gifs)} on her account, {self._saved_today()} saved today"
