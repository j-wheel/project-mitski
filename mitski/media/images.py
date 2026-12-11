import asyncio
import io
import random
import re
import time
from collections import deque

import discord

from mitski.chat.messages import short_name
from mitski.chat.policy import MINOR_MENTION, explicit
from mitski.core import logs
from mitski.core.collections import window_count
from mitski.core.component import Component
from mitski.core.safefetch import CONVERT_TYPES, IMAGE_TYPES, Refused
from mitski.core.text import cut, words_only
from mitski.core.texts import say, wording
from mitski.llm import gpu
from mitski.media import meme

log = logs.get("images")

HOUR = 3600
TRIES = 6
HELD_SEC = 600
USED_KEPT = 300
CONVERT_MAX_SIDE = 2048
SHARE = {
    "type": "object",
    "properties": {
        "post": {"type": "boolean"},
        "kind": {"type": "string", "enum": ["picture", "meme"]},
        "search": {"type": "string", "maxLength": 80},
        "top": {"type": "string", "maxLength": 70},
        "bottom": {"type": "string", "maxLength": 70},
    },
    "required": ["post", "kind", "search", "top", "bottom"],
    "additionalProperties": False,
}
NUDE_WORDS = re.compile(r"\b(?:nud(?:e|ity)|naked|topless|genitals?|sexual|explicit|porn\w*|lingerie|nsfw)\b", re.I)
GORE_WORDS = re.compile(
    r"\b(?:gore|gory|blood(?:y)?|corpse|dead body|mutilat\w*|graphic violence|self[- ]harm)\b",
    re.I,
)
YOUNG_WORDS = re.compile(r"\b(?:young|youthful|petite|school ?uniform|childlike|babyface)\b", re.I)
SAFE, ADULT, UNSAFE = "safe", "adult", "unsafe"
VERDICT_WORD = re.compile(r"(?<![A-Za-z])\**(UNSAFE|ADULT|SAFE)\**(?![A-Za-z])")
NSFW_ASK = re.compile(
    r"\b(?:nsfw|porn\w*|hentai|r34|rule ?34|lewds?|nudes?|naked|xxx|onlyfans|nsfl|explicit|uncensored)\b", re.I
)


def look_kind(kind):
    if kind.startswith("video/"):
        return "video"
    return "gif" if kind == "image/gif" else "image"


def postable(data):
    try:
        from PIL import Image

        try:
            import pillow_heif

            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        im = Image.open(io.BytesIO(data))
        im.seek(0)
        im = im.convert("RGBA")
        im.thumbnail((CONVERT_MAX_SIDE, CONVERT_MAX_SIDE))
        out = io.BytesIO()
        im.save(out, "PNG")
    except Exception as e:
        log.info("couldn't turn a picture into a png (%r), skipping it", e)
        return None, None
    return out.getvalue(), "image/png"


def file_name(query):
    return words_only(re.sub(r"[^\w-]+", "-", str(query).lower()).strip("-"), 40, "-") or "image"


def rating(text):
    text = str(text or "").strip()
    if not text:
        return None, ""
    found = {m.group(1) for m in VERDICT_WORD.finditer(text)}
    said = re.sub(r"\s+", " ", VERDICT_WORD.sub(" ", text)).strip(" *-:")
    if "UNSAFE" in found or GORE_WORDS.search(said):
        return UNSAFE, said
    if "ADULT" in found:
        young = MINOR_MENTION.search(said) or YOUNG_WORDS.search(said)
        return (UNSAFE if young else ADULT), said
    if NUDE_WORDS.search(said) or explicit(said):
        return UNSAFE, said
    return (SAFE if "SAFE" in found else None), said


def verdict(text):
    rated, said = rating(text)
    return (True if rated == SAFE else None if rated is None else False), said


class ImagePoster(Component):
    def __init__(self, app):
        super().__init__(app)
        self.sent_times = deque()
        self.held = {}
        self.last_in = {}
        self.used = deque(maxlen=USED_KEPT)

    def free_to_offer(self, channel):
        if not self.able(channel):
            return False
        last = self.last_in.get(channel.id)
        return last is None or time.monotonic() - last >= float(self.cfg.PICTURE_SPACING_MIN) * 60

    def hold(self, channel, query, found):
        self.held[channel.id] = (query, found, time.monotonic())

    def held_query(self, channel):
        got = self.held.get(getattr(channel, "id", None))
        if got is None:
            return None
        if time.monotonic() - got[2] > HELD_SEC:
            self.held.pop(channel.id, None)
            return None
        return got[0]

    def _take(self, channel):
        query = self.held_query(channel)
        return self.held.pop(channel.id)[1] if query is not None else None

    def why_not(self, channel):
        if not self.cfg.IMAGES:
            return "IMAGES is off"
        if not self.app.search.provider:
            return "there's no search provider (SEARCH_PROVIDER)"
        if channel is None:
            return "there's no channel"
        if self.messages.muted(channel):
            return "the channel is muted"
        if not self.app.extras.can_attach(channel):
            return "she can't attach files there"
        posted = window_count(self.sent_times, HOUR, time.monotonic())
        if posted >= int(self.cfg.IMAGES_PER_HOUR):
            return f"she already posted {posted} pictures this hour (IMAGES_PER_HOUR)"
        return ""

    def able(self, channel):
        return not self.why_not(channel)

    def nsfw_blocked(self, channel, text):
        if not (explicit(text) or NSFW_ASK.search(text or "")):
            return ""
        filters = self.app.media_filter
        if filters.level(channel) == "off":
            return ""
        return filters.capped_by(channel) or f"her media filter is {filters.level(channel)} there"

    def hint(self, channel):
        if not self.able(channel):
            return ""
        unfiltered = self.app.media_filter.level(channel) == "off"
        return wording("media.images_hint") + (" " + wording("media.images_unfiltered") if unfiltered else "")

    async def find(self, query, channel, fresh=False):
        if fresh and channel is not None and self.held_query(channel) != query:
            self.held.pop(channel.id, None)
        held = self._take(channel) if channel is not None else None
        if held is not None:
            return held
        query = words_only(str(query or "").strip(), 120)
        got = await self._pick(query, channel)
        if got is None:
            return None
        data, kind, seen = got
        return {"file": discord.File(io.BytesIO(data), filename=file_name(query) + IMAGE_TYPES[kind]), "seen": seen}

    async def _pick(self, query, channel, still=False):
        if not query or not self.able(channel):
            return None
        level = self.app.media_filter.level(channel)
        rows = await self.app.search.images(query, n=20, level=level)
        if not rows:
            log.info("found no pictures of %r", query)
            return None
        fresh = [r for r in rows if r["url"] not in self.used] or rows
        picks = fresh[:4] + random.sample(fresh[4:12], min(len(fresh[4:12]), 4))
        for row in picks[:TRIES]:
            got = await self._fetch(row["url"])
            if got is None:
                continue
            data, kind = got
            if still and kind.startswith("video/"):
                continue
            if kind in CONVERT_TYPES:
                data, kind = await asyncio.to_thread(postable, data)
                if data is None:
                    continue
            ok, seen = await self._looks_ok(data, kind, channel)
            if not ok:
                continue
            self.sent_times.append(time.monotonic())
            self.last_in[channel.id] = time.monotonic()
            self.used.append(row["url"])
            log.info("found a picture of %r (%s filter)%s", query, level, f": {seen}" if seen else "")
            return data, kind, seen
        log.info("none of the pictures of %r could be used", query)
        return None

    async def share(self, channel, lines, said=""):
        if not self.free_to_offer(channel) or self.app.gpu.locked():
            return None
        memes = bool(self.cfg.MEMES) and meme.available()
        unfiltered = self.app.media_filter.level(channel) == "off"
        plan = await self.app.helper.ask_json(
            say(
                "media.share_system",
                her=short_name(self.me),
                limits=wording("media.share_limits_unfiltered") if unfiltered else wording("media.share_limits"),
            ),
            say(
                "media.share",
                said=cut(said, 300),
                reply=cut(" / ".join(lines), 300),
                kinds=wording("media.share_kinds_memes") if memes else wording("media.share_kinds_pictures"),
            ),
            SHARE,
            160,
        )
        if not plan or not plan.get("post"):
            return None
        search = cut(str(plan.get("search") or "").strip(), 80)
        if len(search) < 3:
            return None
        if memes and plan.get("kind") == "meme":
            top, bottom = (cut(str(plan.get(k) or "").strip(), 70) for k in ("top", "bottom"))
            if top or bottom:
                return await self._meme(channel, search, top, bottom)
        got = await self._pick(search, channel)
        if got is None:
            return None
        data, kind, _seen = got
        return {
            "file": discord.File(io.BytesIO(data), filename=file_name(search) + IMAGE_TYPES[kind]),
            "label": f"picture: {search}",
        }

    async def _meme(self, channel, search, top, bottom):
        if not await self._caption_ok(channel, [t for t in (top, bottom) if t]):
            log.info("skipped a meme whose caption isn't ok here: %r / %r", top, bottom)
            return None
        got = await self._pick(search, channel, still=True)
        if got is None:
            return None
        try:
            data = await asyncio.to_thread(meme.caption, got[0], top, bottom, str(self.cfg.MEME_FONT or ""))
        except Exception as e:
            log.info("couldn't make a meme from %r (%r)", search, e)
            return None
        log.info("made a meme from %r: %r / %r", search, top, bottom)
        label = " / ".join(t for t in (top, bottom) if t)
        return {
            "file": discord.File(io.BytesIO(data), filename=file_name(f"meme {search}") + ".png"),
            "label": f"meme: {label}",
        }

    async def _caption_ok(self, channel, texts):
        policy = self.app.policy
        if policy.clean_lines(texts, channel, minors=policy.minors_here(channel)) != texts:
            return False
        if self.app.blacklist.clean(texts, str(channel)) != texts:
            return False
        return not await policy.judged_unsafe(texts, channel)

    async def _fetch(self, url):
        try:
            return await self.app.fetcher.get_image(url)
        except Refused:
            return None

    @gpu.as_job("image check")
    async def _looks_ok(self, data, kind, channel):
        vision = self.app.vision
        unfiltered = self.app.media_filter.level(channel) == "off"
        if not self.cfg.IMAGE_CHECK and not unfiltered:
            return True, ""
        if not vision.active:
            return False, ""
        try:
            image, _ = await vision.grabber.picture(look_kind(kind), data)
            if image is None:
                return False, ""
            answer = await vision.client.describe(say("media.image_check"), image, 120)
        except Exception as e:
            log.info("couldn't look at a picture before posting it (%r), skipping it", e)
            return False, ""
        rated, seen = rating(answer)
        if rated == SAFE or (rated == ADULT and unfiltered):
            return True, seen
        log.info(
            "skipped a picture that %s: %s", "isn't ok to post here" if rated else "she couldn't tell", seen or answer
        )
        return False, seen
