import asyncio
import random
import re
import time

import discord

from mitski.chat import guard
from mitski.chat.messages import short_name
from mitski.chat.policy import SAFE, explicit
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.texts import say, wording

log = logs.get("nicknames")

NICK_MAX = 32
NICK_MIN = 2
CHECK_EVERY = 1800
FIRST_CHECK = 120
DAY = 86400
PER_DAY = 3
COOLDOWN = 1800
AFTER_REPLY = (4, 15)
WRITE_TOKENS = 40
WRITE_SEC = 30
KEEP = re.compile(r"^\W*(?:keep|same|no change|none)\W*$", re.I)
NOT_IN_A_NICK = re.compile(r"https?://|discord\.gg|<[@#&!:]|@(?:everyone|here)\b|[`\n\r]", re.I)
ASKED = re.compile(
    r"\b(?:change|set|make|put|switch|rename)\s+(?:your|ur|yo)(?:\s+server)?\s+(?:nick(?:name)?|name|display\s*name)"
    r"(?:\s+(?:here|in\s+here|on\s+here|on\s+this\s+server))?\s+(?:to|as|into)\s*[:\-]?\s*(.+)$"
    r"|\b(?:change|rename)\s+(?:yourself|urself)\s+(?:to|as)\s*[:\-]?\s*(.+)$",
    re.I,
)
LIKES_A_LOT = 35
DISLIKES = 0


def clean_nick(raw):
    text = str(raw or "").strip().splitlines()[0] if str(raw or "").strip() else ""
    text = text.strip().strip("\"'“”‘’*_ ").strip()
    text = re.sub(r"\s+", " ", text)
    if not text or NOT_IN_A_NICK.search(text):
        return ""
    if len(text) > NICK_MAX:
        return ""
    return text if len(text) >= NICK_MIN else ""


def asked_for(text):
    m = ASKED.search(text or "")
    if m is None:
        return ""
    wanted = (m.group(1) or m.group(2) or "").strip()
    wanted = re.split(r"\s+(?:pls|plz|please|lol|lmao|now|rn)\b|[?!]", wanted, maxsplit=1, flags=re.I)[0]
    return clean_nick(wanted)


class ServerNicknames(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("server_nicknames.json"))
        self.data = {}
        self.pending = {}

    def load(self):
        saved = self.file.load()
        self.data = {str(k): v for k, v in saved.items() if str(k).isdigit() and isinstance(v, dict)}

    def save(self):
        self.file.save(self.data)

    @property
    def on(self):
        return bool(self.cfg.SERVER_NICKS)

    @staticmethod
    def current(guild):
        me = getattr(guild, "me", None)
        return str(getattr(me, "nick", None) or "")

    def all_current(self):
        return {n for n in (self.current(g) for g in self.app.guilds) if n}

    def can_change(self, guild):
        me = getattr(guild, "me", None)
        if me is None:
            return False
        perms = getattr(me, "guild_permissions", None)
        return perms is None or bool(getattr(perms, "change_nickname", True))

    def _entry(self, guild):
        return self.data.setdefault(str(guild.id), {})

    def changed_today(self, guild):
        now = time.time()
        return [t for t in self._entry(guild).get("changes", []) if now - t < DAY]

    def problem(self, guild, nick):
        if not nick:
            return "that isn't a name she can use"
        if guard.internal(nick) or self.app.blacklist.found(nick):
            return "that isn't a name she can use"
        if not self.app.policy.fits(guild, nick):
            return "that's not ok in a safe-mode server"
        if explicit(nick) and (self.cfg.ADULT_CONTENT != "all_channels" or self.app.policy.mode_in(guild) == SAFE):
            return "that's too explicit for a name everyone there sees"
        lowered = nick.lower()
        for m in getattr(guild, "members", []) or []:
            if self.me is not None and m.id == self.me.id:
                continue
            names = {str(getattr(m, a, "") or "").lower() for a in ("name", "display_name", "global_name", "nick")}
            if lowered in names - {""}:
                return f"that's {short_name(m)}'s name there"
        return ""

    async def set(self, guild, nick, why, by="her"):
        if not self.can_change(guild):
            return f"she can't change her nickname in {guild.name} (no permission)"
        nick = clean_nick(nick) if nick else ""
        if nick:
            problem = self.problem(guild, nick)
            if problem:
                return f"not changing it to {nick!r}: {problem}"
        before = self.current(guild)
        if (before or "") == nick:
            return f"her nickname in {guild.name} already is {nick or 'nothing'}"
        try:
            await guild.me.edit(nick=nick or None)
        except discord.HTTPException as e:
            log.info("couldn't change her nickname in %s: %s", guild.name, e)
            return f"discord didn't let her change it in {guild.name}: {e}"
        entry = self._entry(guild)
        entry["changes"] = [*self.changed_today(guild), time.time()]
        entry["by"] = by
        entry["was"] = before
        self.save()
        shown = nick or "no nickname"
        log.info("her nickname in %s is now %s (was %s): %s", guild.name, shown, before or "none", why)
        relay = getattr(self.app, "relay", None)
        if relay is not None:
            self.app.tasks.spawn(
                relay.post(f"**nickname** {guild.name}: {shown} ({why})"), name=f"nick-relay-{guild.id}"
            )
        return f"her nickname in {guild.name} is now **{shown}**"

    def schedule(self, guild):
        low, high = self.cfg.SERVER_NICK_DAYS
        entry = self._entry(guild)
        entry["next_at"] = time.time() + random.uniform(float(low), float(high)) * DAY
        self.save()

    async def run(self):
        await asyncio.sleep(FIRST_CHECK)
        while True:
            try:
                if self.on:
                    await self.tick()
            except Exception:
                log.warning("nickname check failed", exc_info=True)
            await asyncio.sleep(CHECK_EVERY)

    async def tick(self):
        now = time.time()
        for guild in list(self.app.guilds):
            if not any(c.id in self.cfg.channels for c in getattr(guild, "channels", []) or []):
                continue
            entry = self._entry(guild)
            if not entry.get("next_at"):
                self.schedule(guild)
                continue
            if now < entry["next_at"] or not self.can_change(guild) or self.app.away.state(guild.id):
                continue
            await self.pick(guild, "felt like a new one")
            self.schedule(guild)

    async def pick(self, guild, why, by="her"):
        current = self.current(guild)
        task = say(
            "nicknames.pick",
            server=guild.name,
            name=short_name(self.me) if self.me else "her",
            current=say("nicknames.current", nick=current) if current else wording("nicknames.none"),
            about=self.app.servers.blurb(guild, None) or "",
        )
        try:
            prompt = self.llm.fmt.chat(self.cfg.PERSONA, [["user", task]])
            text = await asyncio.wait_for(self.llm.generate(prompt, n_predict=WRITE_TOKENS, background=True), WRITE_SEC)
        except Exception as e:
            log.info("her model couldn't pick a nickname for %s (%r)", guild.name, e)
            return "her model couldn't pick one right now"
        text = self.llm.fmt.clean(str(text or "")).strip()
        if KEEP.match(text):
            log.info("she keeps her nickname in %s (%s)", guild.name, current or "none")
            return f"she keeps {current or 'no nickname'} in {guild.name}"
        nick = clean_nick(text)
        if not nick:
            log.info("her nickname idea for %s wasn't usable: %r", guild.name, text[:80])
            return "her idea wasn't usable"
        return await self.set(guild, nick, why, by)

    def asked(self, target, channel):
        guild = getattr(channel, "guild", None)
        if not self.on or guild is None or target is None:
            return []
        wanted = asked_for(self.messages.text(target))
        if not wanted:
            return []
        name = self.messages.call(target.author)
        problem = self.problem(guild, wanted) if self.can_change(guild) else "no permission"
        if problem:
            log.info("%s asked her to be %r in %s, she can't: %s", target.author, wanted, guild.name, problem)
            return [say("nicknames.cant", name=name)]
        recent = self.changed_today(guild)
        if len(recent) >= PER_DAY or (recent and time.time() - recent[-1] < COOLDOWN):
            log.info("%s asked her to be %r in %s, she changed it too recently", target.author, wanted, guild.name)
            return [say("nicknames.just_changed", name=name)]
        if random.random() >= self.agree_chance(target.author):
            log.info("%s asked her to be %r in %s, she doesn't feel like it", target.author, wanted, guild.name)
            return [say("nicknames.refuse", name=name, nick=wanted)]
        log.info("%s asked her to be %r in %s, she's doing it", target.author, wanted, guild.name)
        self.pending[guild.id] = (wanted, target.author.id)
        return [say("nicknames.agree", name=name, nick=wanted)]

    def agree_chance(self, user):
        chance = float(self.cfg.SERVER_NICK_ASK_CHANCE)
        if chance <= 0:
            return 0.0
        if self.app.owner.is_owner(getattr(user, "id", None)):
            return 1.0
        like = self.app.feelings.like_of(user) if self.app.feelings.people_on else 0
        if like >= LIKES_A_LOT:
            chance = min(1.0, chance * 1.4)
        elif like < DISLIKES:
            chance *= 0.3
        return chance

    def after_reply(self, channel):
        guild = getattr(channel, "guild", None)
        wanted = self.pending.pop(getattr(guild, "id", None), None)
        if guild is None or wanted is None:
            return
        nick, uid = wanted

        async def later():
            await asyncio.sleep(random.uniform(*AFTER_REPLY))
            await self.set(guild, nick, f"asked to by {uid}", by=str(uid))

        self.app.tasks.spawn(later(), name=f"nick-{guild.id}")

    def note(self, guild):
        nick = self.current(guild) if guild is not None else ""
        return say("nicknames.here", nick=nick) if nick else ""

    def report(self):
        rows = []
        for guild in sorted(self.app.guilds, key=lambda g: g.name.lower()):
            nick = self.current(guild)
            entry = self.data.get(str(guild.id), {})
            when = entry.get("next_at")
            nxt = f", next idea <t:{int(when)}:R>" if when and self.on else ""
            rows.append(f"{guild.name}: **{nick or 'no nickname'}**{nxt}")
        head = f"**server nicknames** {'on' if self.on else 'off'} (SERVER_NICKS)"
        return [head + "\n" + ("\n".join(rows) or "no servers")]
