import io
import random
import re
import time
from collections import deque

import discord

from mitski.chat.policy import explicit
from mitski.core import logs
from mitski.core.collections import window_count
from mitski.core.component import Component
from mitski.core.safefetch import IMAGE_TYPES, Refused
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("images")

HOUR = 3600
TRIES = 6
UNSAFE_WORDS = re.compile(
    r"\b(?:nud(?:e|ity)|naked|topless|genitals?|sexual|explicit|porn\w*|gore|gory|blood(?:y)?|corpse|dead body|"
    r"mutilat\w*|graphic violence|self[- ]harm)\b",
    re.I,
)


def verdict(text):
    lines = [ln.strip() for ln in str(text or "").strip().splitlines() if ln.strip()]
    if not lines:
        return None, ""
    last = lines[-1].upper()
    said = " ".join(lines[:-1]) if last.strip(" .") in ("SAFE", "UNSAFE") else " ".join(lines)
    if "UNSAFE" in last or UNSAFE_WORDS.search(said) or explicit(said):
        return False, said
    return ("SAFE" in last) or None, said


class ImagePoster(Component):
    def __init__(self, app):
        super().__init__(app)
        self.sent_times = deque()

    def able(self, channel):
        if not self.cfg.IMAGES or not self.app.search.provider or channel is None:
            return False
        if self.messages.muted(channel) or not self.app.extras.can_attach(channel):
            return False
        return window_count(self.sent_times, HOUR, time.monotonic()) < int(self.cfg.IMAGES_PER_HOUR)

    def hint(self, channel):
        return wording("media.images_hint") if self.able(channel) else ""

    async def find(self, query, channel):
        query = str(query or "").strip()[:120]
        if not query or not self.able(channel):
            return None
        level = self.app.media_filter.level(channel)
        rows = await self.app.search.images(query, n=20, level=level)
        if not rows:
            log.info("found no pictures of %r", query)
            return None
        picks = rows[:4] + random.sample(rows[4:12], min(len(rows[4:12]), 4))
        for row in picks[:TRIES]:
            got = await self._fetch(row["url"])
            if got is None:
                continue
            data, kind = got
            ok, seen = await self._looks_ok(data, kind, channel)
            if not ok:
                continue
            self.sent_times.append(time.monotonic())
            name = re.sub(r"[^\w-]+", "-", query.lower())[:40].strip("-") or "image"
            log.info("found a picture of %r (%s filter)%s", query, level, f": {seen}" if seen else "")
            return {"file": discord.File(io.BytesIO(data), filename=name + IMAGE_TYPES[kind]), "seen": seen}
        log.info("none of the pictures of %r could be used", query)
        return None

    async def _fetch(self, url):
        try:
            return await self.app.fetcher.get_image(url)
        except Refused:
            return None

    @gpu.as_job("image check")
    async def _looks_ok(self, data, kind, channel):
        vision = self.app.vision
        if not self.cfg.IMAGE_CHECK:
            return True, ""
        if not vision.active:
            return False, ""
        try:
            image, _ = await vision.grabber.picture("gif" if kind == "image/gif" else "image", data)
            if image is None:
                return False, ""
            answer = await vision.client.describe(say("media.image_check"), image, 120)
        except Exception as e:
            log.info("couldn't look at a picture before posting it (%r), skipping it", e)
            return False, ""
        ok, seen = verdict(answer)
        if ok is False or (ok is None and self.app.media_filter.level(channel) != "off"):
            log.info("skipped a picture that might not be ok to post: %s", seen or answer)
            return False, seen
        return True, seen
