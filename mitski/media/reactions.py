import asyncio
import random
import re
import time

import discord

from mitski.chat.messages import short_name
from mitski.core import logs
from mitski.core.collections import window_count
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu, prompt_format
from mitski.media.emojis import emoji_lib
from mitski.media.favorites import LIKED

log = logs.get("reactions")


UNICODE_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿⭐⭕←-⇿]️?")
REACT_MOODS = [
    (
        r"\b(lo+l|lma+o+|lmfa+o+|ha(ha)+h?|he(he)+|kek|xd+|dead|im crying)\b|😂|🤣|💀",
        ["kek", "lol", "lmao", "laugh", "xd", "joy", "skull"],
        ["😂", "💀", "😭"],
    ),
    (r"\b(cry|crying|sad|sob|rip)\b|😢|🥲", ["cry", "sob", "sad", "pain"], ["😢", "🥺", "😭"]),
    (r"\b(love|ily|luv|ty|thx|thanks|thank you)\b|<3|❤|💕|🥰", ["heart", "love", "hug", "pat"], ["❤️", "🥰", "💕"]),
    (r"\b(cute|pretty|blush|uwu)\b|😳|🥺", ["blush", "flushed", "shy", "cute"], ["😳", "🥺"]),
    (
        r"\b(gg|win|won|clutch|ace|goated|lets go+|pog)\b|🔥",
        ["pog", "hype", "fire", "yes", "pepeclap"],
        ["🔥", "💯", "🎉"],
    ),
    (r"\b(wtf|huh|bruh|what)\b|\?\?|🤨", ["huh", "what", "think", "stare", "sus"], ["🤨", "👀", "💀"]),
    (r"\b(gn|good night|sleep|eepy)\b|😴", ["sleep", "eepy", "gn", "bed"], ["😴", "💤"]),
    (r"\b(hi+|hey+|hello|yo|gm|good morning)\b|👋", ["wave", "hi", "hello"], ["👋"]),
    (r"\b(ok|okay|bet|sure|agreed|true|real|fr)\b", ["yes", "ok", "thumbs", "nod"], ["👍", "💯"]),
]


class Reactions(Component):
    @staticmethod
    def mood_pick(text, names_of, options):
        for pattern, words, _ in REACT_MOODS:
            if re.search(pattern, text, re.I):
                fits = [o for o in options if any(w in names_of(o).lower() for w in words)]
                return random.choice(fits) if fits else None
        return None

    def default(self, text, guild):
        for pattern, words, fallback in REACT_MOODS:
            if re.search(pattern, text, re.I):
                custom = [e for e in self.app.emojis.ranked(guild) if any(w in e.name.lower() for w in words)]
                if custom and random.random() < 0.6:
                    return random.choice(custom)
                return random.choice(fallback)
        return None

    def parse(self, out, guild):
        out = prompt_format.SPECIAL.sub("", out).strip()
        if not out or out.lower().startswith("none"):
            return None
        find = self.app.emojis.finder(guild)
        m = re.search(r":?(\w{2,32}):?", out)
        if m:
            e = find.custom(m.group(1))
            if e is not None:
                return e
            uni = find.normal(m.group(1)) if ":" in m.group(0) else None
            if uni:
                return uni
        if emoji_lib is not None:
            found = emoji_lib.emoji_list(out)
            if found:
                return found[0]["emoji"]
        m = UNICODE_EMOJI.search(out)
        return m.group(0) if m else None

    @gpu.as_job("reactions")
    async def pick(self, msg, quick=False):
        text = self.messages.text(msg)
        if not text:
            return None
        guild = msg.guild
        if quick and self.app.gpu.locked():
            return self.default(text, guild)
        names = [f":{e.name}:" for e in self.app.emojis.ranked(guild)[:30]]
        her = short_name(self.me)
        prompt = self.llm.fmt.instruct(
            wording("media.reaction_system"),
            say("media.reaction", name=short_name(msg.author), text=cut(text, 300), her=her)
            + ((" " + say("media.reaction_server_emojis", names=" ".join(names))) if names else "")
            + (" " + wording("media.reaction_answer")),
        )
        try:
            out = await self.llm.generate(prompt, temperature=0.7, n_predict=12, helper=True)
        except Exception:
            log.warning("reaction pick failed", exc_info=True)
            return self.default(text, guild)
        return self.parse(out, guild)

    def allowed(self, channel_id):
        return window_count(self.state.react_times[channel_id], 3600) < self.cfg.MAX_REACTIONS_PER_HOUR

    async def react(self, msg, quick=False, delay=None):
        if not self.cfg.REACTIONS or not self.allowed(msg.channel.id):
            return None
        try:
            emoji = await self.pick(msg, quick)
            if emoji is None:
                return None
            minor = self.app.ages.is_minor(msg.author)
            if self.app.policy.breaks(str(getattr(emoji, "name", emoji)), msg.channel, minor):
                return None
            if delay and not self.messages.instant(msg.channel):
                await asyncio.sleep(delay)
            if self.messages.muted(msg.channel):
                return None
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException as e:
                fallback = self.default(self.messages.text(msg), None) or "👍"
                if getattr(e, "code", None) not in (10014, 50013) or fallback == emoji:
                    raise
                log.warning("reaction %s isn't usable here, using %s instead", emoji, fallback)
                emoji = fallback
                await msg.add_reaction(emoji)
        except discord.HTTPException as e:
            log.warning("reaction failed: %s", e)
            return None
        except Exception:
            log.warning("reaction error", exc_info=True)
            return None
        self.state.react_times[msg.channel.id].append(time.monotonic())
        if str(emoji) in LIKED:
            self.app.favorites.maybe_save(msg, f"reacted {emoji}")
        return emoji

    async def written(self, msg, text):
        if not self.cfg.REACTIONS or not self.allowed(msg.channel.id):
            return None
        emoji = self.parse(text, msg.guild)
        if emoji is None:
            log.info("she wrote a reaction (%s) that isn't an emoji she can use, left it out", text)
            return None
        if self.app.policy.breaks(str(getattr(emoji, "name", emoji)), msg.channel, self.app.ages.is_minor(msg.author)):
            return None
        try:
            await msg.add_reaction(emoji)
        except discord.HTTPException as e:
            log.warning("her reaction %s failed: %s", emoji, e)
            return None
        self.state.react_times[msg.channel.id].append(time.monotonic())
        return emoji

    async def ambient(self, msg):
        if not self.messages.instant(msg.channel):
            await asyncio.sleep(random.uniform(3, 30))
        if self.app.maintenance.paused or getattr(self.app, "stopping", False):
            return
        emoji = await self.react(msg, quick=True)
        if emoji is not None:
            log.info("#%s %s: %s", msg.channel, msg.author, emoji)
