import asyncio
import re

import discord

from mitski.chat.messages import short_name
from mitski.core import logs
from mitski.core.collections import BoundedDict
from mitski.core.component import Component
from mitski.core.texts import say
from mitski.vision import prompts

log = logs.get("avatars")

PICTURE = r"(?:pfp|profile ?pic(?:ture)?|avatar|banner)"
ASKED = re.compile(r"\b(?:pfps?|profile ?pic(?:ture)?s?|avatars?|banners?)\b", re.I)
BANNER = re.compile(r"\bbanners?\b", re.I)
YOURS = re.compile(rf"\b(?:your|ur|yours|urs)\s+(?:own\s+)?{PICTURE}", re.I)
MINE = re.compile(rf"\b(?:my|mine)\s+(?:new\s+)?{PICTURE}", re.I)
THEIRS = re.compile(rf"\b(?:his|her|their|this|that)\s+{PICTURE}", re.I)
LOOK_WAIT_SEC = 20
MOST = 3


def asked_about(text):
    return bool(ASKED.search(text or ""))


class ProfilePictures(Component):
    def __init__(self, app):
        super().__init__(app)
        self.seen = BoundedDict(500)

    def _asset(self, user, guild, banner):
        if banner:
            return getattr(user, "banner", None)
        member = guild.get_member(user.id) if guild is not None and hasattr(guild, "get_member") else None
        return getattr(member or user, "display_avatar", None) or getattr(user, "avatar", None)

    def whose(self, msg):
        text = msg.content or ""
        me = self.me
        found, hers = [], bool(YOURS.search(text))
        for u in getattr(msg, "mentions", None) or []:
            if me is not None and u.id == me.id:
                continue
            found.append(u)
        ref = getattr(getattr(msg, "reference", None), "resolved", None)
        if isinstance(ref, discord.Message) and ref.author != me and (THEIRS.search(text) or not found):
            found.append(ref.author)
        guild = getattr(msg, "guild", None)
        low = text.lower()
        for member in getattr(guild, "members", None) or []:
            if member in found or member == msg.author or (me is not None and member.id == me.id):
                continue
            names = {n.lower() for n in (getattr(member, "display_name", ""), member.name) if n and len(n) >= 3}
            if any(re.search(rf"(?<!\w){re.escape(n)}(?:'?s)?(?!\w)", low) for n in names):
                found.append(member)
        if MINE.search(text) or (not found and not hers):
            found.insert(0, msg.author)
        return list(dict.fromkeys(found))[:MOST], hers

    async def notes(self, msg, channel):
        if msg is None or not self.cfg.VISION or not asked_about(msg.content):
            return ""
        people, hers = self.whose(msg)
        banner = bool(BANNER.search(msg.content or ""))
        if hers:
            await self._fresh_self()
        if not self.app.vision.active or not people:
            return ""
        guild = getattr(channel, "guild", None)
        found = await asyncio.gather(*(self.describe(p, guild, banner) for p in people))
        kind = "banner" if banner else "profile picture"
        return " ".join(
            say("media.their_avatar_note", name=short_name(p), kind=kind, description=d)
            for p, d in zip(people, found, strict=True)
            if d
        )

    async def describe(self, user, guild=None, banner=False):
        if banner and getattr(user, "banner", None) is None:
            try:
                user = await self.app.client.fetch_user(user.id)
            except (discord.HTTPException, AttributeError):
                return ""
        asset = self._asset(user, guild, banner)
        if asset is None:
            return "" if banner else say("media.default_avatar")
        what = "banner" if banner else "pfp"
        key = f"{what}:{user.id}:{getattr(asset, 'key', '')}"
        if key in self.seen:
            return self.seen[key]
        try:
            small = asset.with_size(512) if hasattr(asset, "with_size") else asset
            data = await asyncio.wait_for(small.read(), LOOK_WAIT_SEC)
            vision = self.app.vision
            moving = getattr(asset, "is_animated", lambda: False)()
            image, _ = await vision.grabber.picture("gif" if moving else "image", data)
            if image is None:
                return ""
            kind = "banner" if banner else "profile picture"
            prompt = say("media.look_at_avatar", kind=kind) + " " + prompts.RULES
            text = prompts.tidy_caption(
                await asyncio.wait_for(vision.client.describe(prompt, image), LOOK_WAIT_SEC * 2)
            )
        except Exception as e:
            log.info("couldn't look at %s's %s: %r", short_name(user), what, e)
            return ""
        self.seen[key] = text
        log.info("looked at %s's %s: %s", short_name(user), what, text)
        return text

    async def _fresh_self(self):
        me, own = self.me, self.app.self_profile
        key = getattr(getattr(me, "avatar", None), "key", None) or ""
        if me is None or key == own.data.get("avatar_key"):
            return
        try:
            await asyncio.wait_for(own.refresh(), LOOK_WAIT_SEC * 2)
        except Exception as e:
            log.info("couldn't look at her own new pfp: %r", e)
