import asyncio
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime

import discord
import yaml

from mitski.admin import printchat
from mitski.admin.registry import AMOD, help_text, parse
from mitski.chat import pace
from mitski.chat.blacklist import entries_in
from mitski.chat.policy import ABOUT_MODES, MODES, SAFE
from mitski.config import ConfigError, prefix_problem
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import SNOWFLAKE, cut
from mitski.llm import loaded
from mitski.media.filters import ABOUT as FILTER_ABOUT
from mitski.media.filters import LEVELS as FILTER_LEVELS
from mitski.reminders.timing import describe
from mitski.social.away import ALL
from mitski.social.feelings import BOUNDS, EVENTS_KEPT, fresh_regard

log = logs.get("commands")

CHUNK = 1900
HOURS = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)(?![\d.])")
SMALL_NUMBER = re.compile(r"(?<!\d)\d{1,6}(?!\d)")
PRACTICE_MAX = 200
NUMBERS = re.compile(r"(?<![\w<@#&:])\d+(?!\w)")
CANCEL_WORDS = re.compile(r"\b(?:cancel|remove|delete|forget)\b")
MEMORY_COMMANDS = {"mem", "forget", "note", "set"}
EXPORT_FLAG = re.compile(r"(?:^|\s)--(png|pdf)(?=\s|$)", re.I)
MODE_WORD = re.compile(rf"\b({'|'.join(MODES)})\b", re.I)
PACE_WORD = re.compile(
    r"(?P<reset>\b(?:default|reset|inherit|off|none)\b)|(?P<n>[+-]?\d+(?:\.\d+)?)\s*(?P<unit>h|hr|hrs|hours?|m|min|mins|minutes?)?\b",
    re.I,
)
FILTER_WORD = re.compile(rf"\b({'|'.join(FILTER_LEVELS)})\b", re.I)
HAND_SET = {"like": "like", "trust": "trust", "chemistry": "spark", "spark": "spark", "hurt": "hurt"}


@dataclass(frozen=True)
class LiveList:
    key: str
    added: str
    already: str
    removed: str
    missing: str


CHANNELS = LiveList("CHANNELS", "+ {}", "already in {}", "- {}", "{} wasn't in her channels")
IGNORED = LiveList(
    "IGNORE_USERS", "+ ignoring {}", "already ignoring {}", "- not ignoring {} anymore", "wasn't ignoring {}"
)
NO_SLEEP = LiveList(
    "SLEEP_EXCLUDE",
    "+ never sleeps in {}",
    "already never sleeps in {}",
    "- can sleep in {} again",
    "{} wasn't excluded",
)
NO_VOICE = LiveList(
    "VOICE_EXCLUDE",
    "+ won't hop into vc by herself in {}",
    "already doesn't hop into vc by herself in {}",
    "- can hop into vc by herself in {} again",
    "{} wasn't excluded",
)
NO_DELAY = LiveList(
    "DELAY_EXCLUDE",
    "+ answers as fast as she can in {}",
    "already answers as fast as she can in {}",
    "- takes her time in {} again",
    "{} wasn't excluded",
)
MUTED = LiveList("MUTED_CHANNELS", "+ muted in {}", "already muted in {}", "- unmuted in {}", "wasn't muted in {}")
AMODS = LiveList(
    "AMOD",
    "+ {} is an amod",
    "{} already is an amod",
    "- {} isn't an amod anymore",
    "{} wasn't an amod",
)
MUTE_COMMANDS = {"mute", "unmute"}
NEEDS_IDS = {
    "block",
    "unblock",
    "addchannel",
    "delchannel",
    "ignoreuser",
    "unignoreuser",
    "sleepexclude",
    "sleepinclude",
    "novoice",
    "yesvoice",
    "nodelay",
    "yesdelay",
    "sleep",
    "addp",
    "delp",
}


def pace_minutes(number, unit):
    minutes = float(number)
    return minutes * 60 if unit and unit.lower().startswith("h") else minutes


def pieces(text, size=CHUNK):
    while len(text) > size:
        at = text.rfind("\n\n", 0, size)
        at = at if at > 0 else text.rfind("\n", 0, size)
        at = at if at > 0 else size
        yield text[:at]
        text = text[at:].lstrip("\n")
    if text:
        yield text


def uptime(seconds):
    minutes = int(seconds // 60)
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return f"{days}d {hours}h"
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


class AdminCommands(Component):
    def in_charge(self, author):
        if self.app.owner.is_owner(author):
            return True
        return bool(self.cfg.MITSKI_SELF_COMMANDS) and self.me is not None and author.id == self.me.id

    def can_use(self, msg):
        where = self.cfg.COMMAND_CHANNEL
        return self.in_charge(msg.author) and (not where or msg.channel.id == where)

    def is_amod(self, msg):
        author, amod = msg.author, self.cfg.amod
        return author.id in amod or any(role.id in amod for role in getattr(author, "roles", None) or ())

    def guild_label(self, gid):
        g = self.messages.guild(gid)
        return f"{g.name} `{g.id}`" if g is not None else f"`{gid}` (she isn't in that server)"

    def channel_label(self, cid):
        ch = self.app.get_channel(cid)
        if ch is None:
            return f"`{cid}` (she can't see that channel)"
        where = getattr(getattr(ch, "guild", None), "name", None)
        return f"#{getattr(ch, 'name', cid)} `{cid}`" + (f" ({where})" if where else "")

    def user_label(self, uid):
        u = self.app.get_user(uid)
        return f"<@{uid}> `{uid}`" + (f" ({u.name})" if u is not None else "")

    def amod_label(self, i):
        for guild in self.app.guilds:
            role = guild.get_role(i)
            if role is not None:
                return f"role @{role.name} `{i}` ({guild.name})"
        return self.user_label(i)

    def server_ids(self, ids):
        return list(dict.fromkeys(getattr(self.messages.guild(i), "id", i) for i in ids))

    def forget_user(self, uid):
        self.state.forget_user(uid)
        return self.memory.people.pop(str(uid), None) is not None

    async def dispatch(self, msg):
        call = parse(msg.content, self.cfg.COMMAND_PREFIX)
        if call is None:
            return False
        call.channel = msg.channel
        owner = self.in_charge(msg.author)
        if self.can_use(msg) or (owner and call.name in MUTE_COMMANDS):
            await self._run(call, msg.channel)
        elif not owner and call.name in AMOD and self.is_amod(msg):
            await self.reply(msg.channel, "\n".join(await self._as_amod(call, msg.author)))
        return True

    async def _as_amod(self, call, author):
        if call.name == "help":
            return [help_text(self.cfg.COMMAND_PREFIX, call.rest, amod=True)]
        if call.name == "stats":
            return [
                self.app.metrics.report(),
                self.llm.cache_report(),
                *self.llm.gpu_use.report(),
                f"{len(self.app.tasks)} background tasks running",
            ]
        if call.name == "models":
            return await loaded.describe(self.app)
        if call.name == "mood":
            return [self.app.feelings.report(reasons=False)]
        words = call.rest.split()
        if len(words) > 1:
            return ["look-up only"]
        uid, problem = (author.id, None) if not words else await self._amod_target(words[0], author, call.channel)
        if problem:
            return [problem]
        memory, you = self.memory, uid == author.id
        if memory.opted_out(uid):
            return ["you opted out with forgetme" if you else "they opted out"]
        d = memory.get(uid)
        if d is None:
            return ["nothing on you yet" if you else "nothing on them yet"]
        if call.name == "feel":
            return [self.app.feelings.describe_person(d, uid)]
        return [memory.describe(d)]

    async def _amod_target(self, word, author, channel):
        word = word.strip()
        if word.lower() in ("me", "myself"):
            return author.id, None
        guild = getattr(channel, "guild", None)
        if re.fullmatch(r"<@!?\d+>|\d{15,21}", word):
            uid = int(re.sub(r"\D", "", word))
        else:
            found, _d = self.memory.find_person(word.lower())
            named = getattr(guild, "get_member_named", None)
            member = named(word) if found is None and named is not None else None
            uid = int(found) if found is not None else getattr(member, "id", None)
            if uid is None:
                return None, f"no one called `{word}`"
        if uid == author.id:
            return uid, None
        if guild is None:
            return None, "only yourself in dms"
        if self.me is not None and uid == self.me.id:
            return None, "not her"
        if not await self._in_server(guild, uid):
            return None, "not in this server"
        return uid, None

    async def _in_server(self, guild, uid):
        if guild.get_member(uid) is not None:
            return True
        fetch = getattr(guild, "fetch_member", None)
        if fetch is None:
            return False
        try:
            return await fetch(uid) is not None
        except discord.HTTPException:
            return False

    async def _run(self, call, channel):
        if call.name in MEMORY_COMMANDS:
            await self.memory.command(channel, call.name, call.rest.split())
            return
        if call.name == "printchat":
            await self._printchat(call, channel)
            return
        try:
            out = await getattr(self, f"_{call.name}")(call)
        except (OSError, ValueError, yaml.YAMLError, ConfigError) as e:
            out = [f"changed, but not saved to the config: {e}"]
            log.warning("saving %s failed", call.cmd, exc_info=True)
        if call.name in NEEDS_IDS:
            skipped = [n for n in NUMBERS.findall(call.rest) if not SNOWFLAKE.fullmatch(n)]
            if skipped:
                out.append(f"skipped {', '.join(f'`{n}`' for n in skipped)} (not discord ids)")
        if call.name in NEEDS_IDS and not call.ids:
            out.append(f"usage: `{call.cmd} <id ...>`")
        elif call.name in NEEDS_IDS:
            log.info("%s %s", call.cmd, " ".join(map(str, call.ids)))
        await self.reply(channel, "\n".join(out))

    async def reply(self, channel, text):
        for piece in pieces(text):
            sent = await channel.send(piece, allowed_mentions=discord.AllowedMentions.none())
            self.state.command_replies.add(sent.id)

    def _add(self, spec, live, ids, label, refuse=None, after=None):
        saved, out = self.cfg.saved_list(spec.key), []
        for i in ids:
            problem = refuse(i) if refuse else None
            if problem:
                out.append(problem)
            elif i in live and i in saved:
                out.append(spec.already.format(label(i)))
            else:
                if i not in saved:
                    saved.append(i)
                live.add(i)
                out.append(spec.added.format(label(i)) + ((after(i) if after else "") or ""))
        if ids:
            self.cfg.save_list(spec.key, saved)
        return out

    def _remove(self, spec, live, ids, label, after=None):
        saved, out = self.cfg.saved_list(spec.key), []
        for i in ids:
            if i not in live and i not in saved:
                out.append(spec.missing.format(label(i)))
                continue
            live.discard(i)
            saved = [s for s in saved if s != i]
            if after:
                after(i)
            out.append(spec.removed.format(label(i)))
        if ids:
            self.cfg.save_list(spec.key, saved)
        return out

    def _not_a_chat_channel(self, cid):
        return f"`{cid}` is the log channel" if cid == self.cfg.LOG_CHANNEL else None

    def _cant_ignore(self, uid):
        if self.me and uid == self.me.id:
            return "can't ignore herself"
        if self.app.owner.is_owner(uid):
            return "can't ignore the owner"
        return None

    def _forget_on_ignore(self, uid):
        return " (memory wiped)" if self.forget_user(uid) else ""

    def _wake_up(self, gid):
        self.app.away.wake(gid)
        return ""

    async def _addchannel(self, call):
        return self._add(CHANNELS, self.cfg.channels, call.ids, self.channel_label, refuse=self._not_a_chat_channel)

    async def _delchannel(self, call):
        return self._remove(CHANNELS, self.cfg.channels, call.ids, self.channel_label, after=self.state.forget_channel)

    def _left(self, channel):
        self.state.forget_channel(channel.id)
        if self.app.voice.where(channel.guild) == channel:
            self.app.tasks.spawn(self.app.voice.leave("muted"), name="voice-leave")

    def _server_channels(self, call):
        if call.ids:
            found = {i: self.app.get_channel(i) for i in dict.fromkeys(call.ids)}
            return [c for c in found.values() if getattr(c, "guild", None) is not None], [
                f"`{i}` isn't a server channel she can see"
                for i, c in found.items()
                if getattr(c, "guild", None) is None
            ]
        channel = call.channel
        return ([channel], []) if getattr(channel, "guild", None) is not None else ([], ["servers only"])

    async def _mute(self, call):
        channels, out = self._server_channels(call)
        for channel in channels:
            out += self._add(
                MUTED, self.cfg.muted, [channel.id], self.channel_label, after=lambda _, c=channel: self._left(c)
            )
        return out

    async def _unmute(self, call):
        channels, out = self._server_channels(call)
        if channels:
            out += self._remove(MUTED, self.cfg.muted, [c.id for c in channels], self.channel_label)
        return out

    async def mode_target(self, i):
        guild = self.messages.guild(i)
        if guild is not None:
            return guild.id, self.guild_label(guild.id)
        channel = self.app.get_channel(i)
        if isinstance(channel, (discord.DMChannel, discord.GroupChannel)):
            return channel.id, self.chat_label(channel)
        user = self.app.get_user(i)
        if user is None:
            return None, f"`{i}` isn't a server, dm, group chat or person she knows"
        dm = getattr(user, "dm_channel", None)
        if dm is None:
            try:
                dm = await user.create_dm()
            except discord.HTTPException as e:
                return None, f"couldn't open her dms with {self.user_label(i)} ({e})"
        return dm.id, self.chat_label(dm)

    @staticmethod
    def chat_label(channel):
        if isinstance(channel, discord.DMChannel):
            who = getattr(channel, "recipient", None)
            return f"dms with {getattr(who, 'name', '?')} `{channel.id}`"
        names = ", ".join(getattr(u, "name", "?") for u in list(getattr(channel, "recipients", None) or [])[:4])
        return f"group chat {getattr(channel, 'name', None) or names or '?'} `{channel.id}`"

    async def _modeset(self, call):
        word = MODE_WORD.search(call.rest)
        if word is None or not call.ids:
            return [
                f"usage: `{self.cfg.COMMAND_PREFIX}modeset <{'|'.join(MODES)}> <server, dm, group chat or user id ...>`"
            ]
        mode, out = word.group(1).lower(), []
        for i in dict.fromkeys(call.ids):
            key, label = await self.mode_target(i)
            if key is None:
                out.append(label)
                continue
            self.app.policy.set_mode(key, mode)
            out.append(f"{label} is now **{mode}**")
        return out

    async def _mode(self, call):
        if call.ids:
            key, label = await self.mode_target(call.ids[0])
            if key is None:
                return [label]
        else:
            key = self.app.policy.key_of(call.channel)
            guild = getattr(call.channel, "guild", None)
            label = self.guild_label(guild.id) if guild is not None else self.chat_label(call.channel)
        mode = self.app.policy.modes.get(key, SAFE)
        return [f"{label} is **{mode}**: {ABOUT_MODES[mode]}"]

    async def _modes(self, call):
        policy = self.app.policy
        about = "\n".join(f"**{m}**: {ABOUT_MODES[m]}" for m in MODES)
        servers = "\n".join(
            f"{policy.mode_in(g)} · {self.guild_label(g.id)}" for g in sorted(self.app.guilds, key=lambda g: g.name)
        )
        guild_ids = {g.id for g in self.app.guilds}
        chats = []
        for key, mode in sorted(policy.modes.items()):
            if key in guild_ids:
                continue
            channel = self.app.get_channel(key)
            chats.append(f"{mode} · {self.chat_label(channel) if channel is not None else f'`{key}`'}")
        dms = "\n".join(chats) or "all safe"
        return [f"{about}\n\n**servers**\n{servers or 'none'}\n\n**dms and group chats**\n{dms}"]

    async def _mediafilter(self, call):
        word = FILTER_WORD.search(call.rest)
        if word is None or not call.ids:
            return [
                f"usage: `{self.cfg.COMMAND_PREFIX}mediafilter <{'|'.join(FILTER_LEVELS)}> "
                "<server, dm, group chat or user id ...>`"
            ]
        level, out = word.group(1).lower(), []
        for i in dict.fromkeys(call.ids):
            key, label = await self.mode_target(i)
            if key is None:
                out.append(label)
                continue
            self.app.media_filter.set(key, level)
            out.append(f"{label}: gifs and pictures are now **{level}**")
        return out

    async def _mediafilters(self, call):
        filters = self.app.media_filter
        about = "\n".join(f"**{f}**: {FILTER_ABOUT[f]}" for f in FILTER_LEVELS)
        own = []
        for key, level in sorted(filters.levels.items()):
            guild = self.messages.guild(key)
            channel = None if guild is not None else self.app.get_channel(key)
            label = (
                self.guild_label(key)
                if guild is not None
                else self.chat_label(channel)
                if channel is not None
                else f"`{key}`"
            )
            own.append(f"{level} · {label}")
        listing = "\n".join(own) or "none"
        return [
            f"{about}\n\neverywhere else: **{filters.default}** (MEDIA_FILTER)\n\n**their own**\n{listing}\n"
            "-# safe-mode chats are always strict, and off only works where ADULT_CONTENT allows explicit stuff and "
            "nobody in the chat is a minor"
        ]

    @staticmethod
    def to_console(call, lines):
        if getattr(call.channel, "dashboard", None) is not None:
            return lines
        for line in lines:
            log.info("%s: %s", call.name, line)
        return []

    async def _sessions(self, call):
        return self.app.device.lines()

    async def _wordle(self, call):
        words = call.rest.split()
        if words and words[0].lower() == "status":
            return self.to_console(call, self.app.wordle.report())
        again = bool(words) and words[0].lower() == "force"
        channel = self.app.get_channel(call.ids[0]) if call.ids else call.channel
        problem = self.app.wordle.cant_play(channel)
        if problem:
            return self.to_console(call, [problem])
        if self.app.wordle.played_today() and not again:
            return self.to_console(call, ["she already played today's wordle, `wordle force` plays anyway"])
        self.app.tasks.spawn(self._wordle_now(channel, again), name="wordle-now")
        return self.to_console(call, [f"playing today's wordle in #{channel.name}, this takes a minute or two"])

    async def _wordle_now(self, channel, again):
        out = await self.app.wordle.play(channel, forced=True, again=again)
        log.info("wordle in #%s: %s", channel.name, out)

    async def _addp(self, call):
        return self._add(AMODS, self.cfg.amod, call.ids, self.amod_label)

    async def _delp(self, call):
        return self._remove(AMODS, self.cfg.amod, call.ids, self.amod_label)

    async def _listp(self, call):
        listing = [self.amod_label(i) for i in sorted(self.cfg.amod)]
        return [f"**amods ({len(listing)})**\n" + ("\n".join(listing) or "nobody")]

    async def _ignoreuser(self, call):
        return self._add(
            IGNORED, self.cfg.ignored, call.ids, self.user_label, refuse=self._cant_ignore, after=self._forget_on_ignore
        )

    async def _unignoreuser(self, call):
        return self._remove(IGNORED, self.cfg.ignored, call.ids, self.user_label)

    async def _sleepexclude(self, call):
        return self._add(
            NO_SLEEP,
            self.cfg.sleep_exclude,
            self.server_ids(call.ids),
            self.guild_label,
            after=self._wake_up,
        )

    async def _sleepinclude(self, call):
        return self._remove(NO_SLEEP, self.cfg.sleep_exclude, self.server_ids(call.ids), self.guild_label)

    async def _novoice(self, call):
        return self._add(NO_VOICE, self.cfg.voice_exclude, self.server_ids(call.ids), self.guild_label)

    async def _yesvoice(self, call):
        return self._remove(NO_VOICE, self.cfg.voice_exclude, self.server_ids(call.ids), self.guild_label)

    async def _listnovoice(self, call):
        listing = [self.guild_label(g) for g in sorted(self.cfg.voice_exclude)]
        return [f"**no vc by herself ({len(listing)})**\n" + ("\n".join(listing) or "none, she can hop in anywhere")]

    async def _nodelay(self, call):
        return self._add(NO_DELAY, self.cfg.no_delay, self.server_ids(call.ids), self.guild_label)

    async def _yesdelay(self, call):
        return self._remove(NO_DELAY, self.cfg.no_delay, self.server_ids(call.ids), self.guild_label)

    async def _listnodelay(self, call):
        listing = [self.guild_label(g) for g in sorted(self.cfg.no_delay)]
        return [f"**no delays ({len(listing)})**\n" + ("\n".join(listing) or "none, she takes her time everywhere")]

    async def pace_target(self, i):
        guild = self.app.get_guild(i)
        if guild is not None:
            return guild.id, self.guild_label(guild.id)
        channel = self.app.get_channel(i)
        if channel is not None and getattr(channel, "guild", None) is not None:
            return channel.id, self.channel_label(channel.id)
        return await self.mode_target(i)

    def pace_label(self, key):
        guild = self.app.get_guild(key)
        if guild is not None:
            return self.guild_label(key)
        channel = self.app.get_channel(key)
        if channel is None:
            return f"`{key}`"
        return self.channel_label(key) if getattr(channel, "guild", None) is not None else self.chat_label(channel)

    async def _pace(self, call):
        rest = SNOWFLAKE.sub(" ", call.rest).strip().lower()
        word = PACE_WORD.search(rest)
        if word is None or not call.ids:
            low, high = self.app.pace.bounds
            return [
                f"usage: `{self.cfg.COMMAND_PREFIX}pace <minutes|default> <server, channel, dm or user id ...>`, "
                f"from {low:g} to {high:g} minutes (like `{self.cfg.COMMAND_PREFIX}pace 10 <id>` or "
                f"`{self.cfg.COMMAND_PREFIX}pace -5 <id>`)"
            ]
        minutes = None if word.group("reset") else pace_minutes(word.group("n"), word.group("unit"))
        out = []
        for i in dict.fromkeys(call.ids):
            key, label = await self.pace_target(i)
            if key is None:
                out.append(label)
                continue
            now = self.app.pace.set(key, minutes)
            if now is None:
                inherited = self.app.pace.minutes(self.app.get_channel(key) or self.app.get_guild(key))
                out.append(f"{label}: back to {pace.words(inherited)}")
            else:
                out.append(f"{label}: {pace.words(now)} (`{pace.short(now)}`)")
        return out

    async def _nick(self, call):
        rest = SNOWFLAKE.sub(" ", call.rest).strip()
        guild = self.app.get_guild(call.ids[0]) if call.ids else getattr(call.channel, "guild", None)
        if guild is None or not rest:
            return [f"usage: `{self.cfg.COMMAND_PREFIX}nick <server id> <nickname | off | auto>`"]
        nicks = self.app.nicknames
        word = rest.lower()
        if word in ("auto", "pick", "random"):
            return [await nicks.pick(guild, "told to pick one", by="owner")]
        if word in ("off", "clear", "none", "reset"):
            return [await nicks.set(guild, "", "told to clear it", by="owner")]
        return [await nicks.set(guild, rest, "told to", by="owner")]

    async def _mind(self, call):
        mind = self.app.mind
        words = call.rest.split()
        word = words[0].lower() if words else ""
        if word in ("think", "now"):
            if mind.thinking:
                return ["she's already thinking things over"]
            started = time.monotonic()
            changes = await mind.think_now(forced=True)
            took = f" ({time.monotonic() - started:.0f}s)"
            return [f"**thought it over**{took}\n" + ("\n".join(changes) or "nothing new came of it")]
        if word == "forget" and len(words) > 1:
            return mind.forget(words[1])
        if word in ("diary", "journal"):
            entries = mind.data["journal"][-5:]
            return ["\n\n".join(f"**{j['day']}** {j['text']}" for j in entries) or "no diary entries yet"]
        if word == "read" and len(words) > 1:
            uid = call.ids[0] if call.ids else self.memory.find_person(" ".join(words[1:]))[0]
            read = mind.data["reads"].get(str(uid)) if uid else None
            if not read:
                return ["she hasn't thought about them from their side yet"]
            guesses = "\n".join(
                f"`{g['id']}` ({g.get('kind', '')}, {g.get('score', 0.5):.1f}) {g['text']}"
                for g in read.get("guesses", [])
            )
            approach = f"\n**next time** {read['approach']}" if read.get("approach") else ""
            return [f"**her read on {read.get('name')}**\n{guesses or 'nothing'}{approach}"]
        return mind.report()

    async def _freezem(self, call):
        return self._freeze(call, True)

    async def _unfreezem(self, call):
        return self._freeze(call, False)

    def _freeze(self, call, on):
        memory = self.memory
        if not call.ids:
            frozen = [f"{d.get('name')} `{uid}`" for uid, d in memory.people.items() if memory.frozen(d)]
            if on:
                return ["**frozen memories**\n" + ("\n".join(frozen) or "nobody")]
            return [f"usage: `{self.cfg.COMMAND_PREFIX}unfreezem <user id ...>`"]
        out = []
        for uid in dict.fromkeys(call.ids):
            d = memory.people.get(str(uid))
            if d is None:
                out.append(f"she doesn't remember anything about {self.user_label(uid)} yet")
            elif memory.frozen(d) == on:
                out.append(f"{d.get('name')} is {'already' if on else 'not'} frozen")
            else:
                memory.freeze(uid, on)
                out.append(
                    f"froze her memory of {d.get('name')}: she keeps what she knows and learns nothing new"
                    if on
                    else f"{d.get('name')} isn't frozen anymore, she'll take notes on them again"
                )
        return out

    async def _nicks(self, call):
        return self.app.nicknames.report()

    async def _paces(self, call):
        p = self.app.pace
        low, high = p.bounds
        lines = [f"**everywhere else**: {pace.words(p.default)} (REPLY_PACE_MIN, {low:g} to {high:g} min allowed)"]
        lines += [f"`{pace.short(m)}` · {self.pace_label(k)}" for k, m in sorted(p.paces.items(), key=lambda kv: kv[1])]
        if len(lines) == 1:
            lines.append("nowhere has a pace of its own")
        return ["\n".join(lines)]

    async def _listchannels(self, call):
        listing = [self.channel_label(c) for c in sorted(self.cfg.channels)]
        return [f"**her channels ({len(listing)})**\n" + ("\n".join(listing) or "none")]

    async def _block(self, call):
        out = []
        for uid in call.ids:
            user = self.app.get_user(uid) or self.app.client.get_user(uid)
            if user is None:
                try:
                    user = await self.app.client.fetch_user(uid)
                except discord.HTTPException as e:
                    out.append(f"couldn't find `{uid}`: {e}")
                    continue
            out.append(await self.app.blocking.block(user, "told to with !block", delay=False))
        return out

    async def _unblock(self, call):
        return [await self.app.blocking.unblock(uid) for uid in call.ids]

    async def _blocked(self, call):
        listing = [self.user_label(u) for u in sorted(self.app.blocking.blocked)]
        return [f"**blocked ({len(listing)})**\n" + ("\n".join(listing) or "nobody")]

    async def _listusers(self, call):
        listing = [self.user_label(u) for u in sorted(self.cfg.ignored)]
        return [f"**ignored users ({len(listing)})**\n" + ("\n".join(listing) or "nobody")]

    async def _listsleep(self, call):
        return [self.app.away.listing(self.guild_label)]

    async def _sleep(self, call):
        nums = HOURS.findall(call.rest)
        hours = float(nums[0]) if nums else None
        out = []
        for gid in self.server_ids(call.ids):
            guild = self.messages.guild(gid)
            if guild is None:
                out.append(f"she isn't in `{gid}`")
                continue
            await self.app.sleep.go_away(guild, hours, why="told to", bye=False)
            out.append(f"asleep in {self.guild_label(gid)} for {self.app.away.sleep_left(gid) / 60:.1f}h")
        return out

    async def _wake(self, call):
        targets = self.server_ids(call.ids)
        if not call.ids and "all" in call.rest.lower():
            targets = [int(g) for g in list(self.app.away.data["sleep"])]
        if not targets:
            return [f"give me a server id, or `{call.cmd} all`"]
        return [f"{'woke up' if self.app.away.wake(g) else 'already awake'} in {self.guild_label(g)}" for g in targets]

    async def _reminders(self, call):
        store, low = self.app.reminders, call.rest.lower()
        if CANCEL_WORDS.search(low):
            gone = store.cancel(int(n) for n in SMALL_NUMBER.findall(call.rest))
            return ["\n".join(f"- #{r.id}: {r.what}" for r in gone) or "no such reminder"]
        if "clear" in low:
            return [f"cleared {len(store.cancel([r.id for r in store.items]))} reminders"]
        now = self.app.clock.now()
        rows = [
            f"#{r.id} {self.user_label(r.user)} {describe(datetime.fromtimestamp(r.due, now.tzinfo), now)}: {r.what}"
            for r in store.upcoming()
        ]
        return [f"**reminders ({len(rows)})**\n" + ("\n".join(rows) or "none")]

    async def _printchat(self, call, channel):
        flag = EXPORT_FLAG.search(call.rest)
        kind = flag.group(1).lower() if flag else "pdf"
        who = EXPORT_FLAG.sub(" ", call.rest).strip()
        if not who:
            await self.reply(
                channel, f"usage: `{self.cfg.COMMAND_PREFIX}printchat [--png|--pdf] <user or dm channel id>`"
            )
            return
        target = await self._dm_for(call, who)
        if target is None:
            await self.reply(channel, f"no dm with `{who}`")
            return
        browser = printchat.find_browser(self.cfg.PRINTCHAT_BROWSER)
        if browser is None:
            await self.reply(channel, "no chrome or edge found, set `PRINTCHAT_BROWSER`")
            return
        title, _, slug = printchat.describe(target, self.me)
        await self.reply(channel, f"printing {title}...")
        with tempfile.TemporaryDirectory(prefix="printchat-", ignore_cleanup_errors=True) as tmp:
            try:
                out, count, pictures = await printchat.make(self.app, target, tmp, browser, kind)
            except (RuntimeError, OSError, discord.HTTPException) as e:
                log.warning("printchat failed", exc_info=True)
                await self.reply(channel, f"couldn't print it: {e}")
                return
            safe = re.sub(r"[^\w-]+", "-", slug).strip("-") or "chat"
            name = f"dm-{safe}-{self.app.clock.now():%Y-%m-%d}.{kind}"
            size = f"{out.stat().st_size / 1024 / 1024:.1f} MB"
            if pictures is None:
                keep = self.cfg.paths.data_file("exports") / name
                keep.parent.mkdir(parents=True, exist_ok=True)
                keep.write_bytes(out.read_bytes())
                await self.reply(channel, f"{size}, too big for discord. saved to `{keep}`")
                return
            note = f"{count} messages, {size}" + ("" if pictures else ", without pictures (too big with them)")
            sent = await channel.send(
                note, file=discord.File(str(out), filename=name), allowed_mentions=discord.AllowedMentions.none()
            )
            self.state.command_replies.add(sent.id)
        log.info("printed the dm %s: %s", title, note)

    async def _dm_for(self, call, text):
        for i in call.ids:
            found = self.app.get_channel(i)
            if isinstance(found, (discord.DMChannel, discord.GroupChannel)):
                return found
            user = self.app.get_user(i)
            if user is None:
                try:
                    user = await self.app.fetch_user(i)
                except discord.HTTPException:
                    continue
            return user.dm_channel or await user.create_dm()
        if call.ids:
            return None
        who = text.lstrip("@").lower()
        dms = [c for c in getattr(self.app.client, "private_channels", None) or [] if isinstance(c, discord.DMChannel)]

        def names(c):
            u = c.recipient
            return {
                str(n).lower() for n in (u.name, getattr(u, "display_name", ""), getattr(u, "global_name", "")) if n
            }

        for match in (lambda c: who in names(c), lambda c: any(n.startswith(who) for n in names(c))):
            found = next((c for c in dms if match(c)), None)
            if found is not None:
                return found
        uid, _ = self.memory.find_person(who)
        user = self.app.get_user(int(uid)) if uid else None
        return (user.dm_channel or await user.create_dm()) if user is not None else None

    async def _mood(self, call):
        return [self.app.feelings.report()]

    async def _feel(self, call):
        words = call.rest.split()
        if not words:
            return [f"usage: `{self.cfg.COMMAND_PREFIX}feel <who> [reset | like/trust/chemistry/hurt <number>]`"]
        uid, d = self.memory.find_person(words[0])
        if d is None:
            return [f"no one called `{words[0]}`"]
        feelings, rest = self.app.feelings, [w.lower() for w in words[1:]]
        out = []
        if rest[:1] == ["reset"]:
            d["regard"] = fresh_regard()
            out.append("reset to neutral")
        elif len(rest) >= 2 and rest[0] in HAND_SET and re.fullmatch(r"-?\d+(\.\d+)?", rest[1]):
            dim = HAND_SET[rest[0]]
            r = feelings.regard(d)
            low, high = BOUNDS[dim]
            before = r[dim]
            r[dim] = max(low, min(high, float(rest[1])))
            if dim == "hurt":
                r["hurt_t"], r["hurt_why"] = time.time(), "set by hand"
            r["events"] = (
                r.get("events", [])
                + [{"t": time.time(), "kind": "set_by_hand", "i": 1, "d": {dim: r[dim] - before}, "src": "hand"}]
            )[-EVENTS_KEPT:]
            out.append(f"{rest[0]} set to {r[dim]:g}")
        self.memory.dirty = True
        return [*out, feelings.describe_person(d, int(uid))]

    async def _routine(self, call):
        routine, word = self.app.routine, call.rest.strip().lower()
        if word in ("redo", "again", "new"):
            return [routine.redo()]
        if word in ("on", "off", "toggle"):
            on = not routine.on if word == "toggle" else word == "on"
            if on == routine.on:
                return [f"routine already {'on' if on else 'off'}"]
            routine.switch(on)
            self.cfg.save_value("ROUTINE", on)
            return [f"routine {'on' if on else 'off'}"]
        return [routine.listing()]

    async def _busy(self, call):
        found = SMALL_NUMBER.search(call.rest)
        minutes = int(found.group(0)) if found else 30
        what = (call.rest[found.end() :] if found else call.rest).strip() or "busy"
        self.app.routine.set_busy(minutes, what)
        return [f"{what} for {minutes} min" if self.app.routine.on else "routine is off"]

    async def _free(self, call):
        found = SMALL_NUMBER.search(call.rest)
        minutes = int(found.group(0)) if found else 60
        self.app.routine.set_free(minutes)
        return [f"free for {minutes} min"]

    async def _stats(self, call):
        return [
            f"up {uptime(time.monotonic() - self.app.up_since)}",
            self.app.metrics.report(),
            self.state.stats(),
            self.llm.cache_report(),
            *self.llm.gpu_use.report(),
            self.app.downtime.report(),
            self.app.maintenance.report(),
            self.app.practice.report(),
            self.app.gate.report(),
            self.app.favorites.report(),
            self.app.twitter.report(),
            self.app.drift.report(),
            f"{len(self.app.tasks)} background tasks running",
        ]

    async def _blacklist(self, call):
        blacklist = self.app.blacklist
        word, _, rest = call.rest.strip().partition(" ")
        verb = word.lower()
        if verb in ("add", "remove", "rm", "del", "delete", "clear"):
            entries = entries_in(rest)
        else:
            verb, entries = ("add", entries_in(call.rest)) if call.rest.strip() else ("list", [])
        if verb == "list" or (verb != "clear" and not entries):
            have = blacklist.entries
            listed = "\n".join(f"- `{e}`" for e in have) or "empty"
            usage = f"`{call.cmd} add|remove <word, ...>` · `{call.cmd} clear`"
            return [f"**blacklist** ({len(have)})\n{listed}\n-# {usage}"]
        if verb == "clear":
            gone = blacklist.remove(blacklist.entries)
            return [f"cleared {len(gone)}" if gone else "already empty"]
        if verb == "add":
            added = blacklist.add(entries)
            already = [e for e in entries if e not in added]
            return [f"+ `{e}`" for e in added] + [f"`{e}` already on it" for e in already]
        gone = blacklist.remove(entries)
        missing = [e for e in entries if e not in gone]
        return [f"- `{e}`" for e in gone] + [f"`{e}` not on it" for e in missing]

    async def _practice(self, call):
        maintenance, practice, word = self.app.maintenance, self.app.practice, call.rest.strip().lower()
        practising = maintenance.running and maintenance.kind == "practice"
        if word in ("stop", "cancel", "off"):
            return [maintenance.stop() if practising else "not practising"]
        if word in ("status", "st"):
            return [maintenance.report() if practising else practice.report()]
        if maintenance.running:
            return [maintenance.report()]
        problem = practice.problem()
        if problem:
            return [problem]
        found = SMALL_NUMBER.search(word)
        count = min(int(found.group(0)), PRACTICE_MAX) if found else practice.left_today()
        if count <= 0:
            done = self.cfg.PRACTICE_PER_DAY
            return [f"already practised on {done} chats today (PRACTICE_PER_DAY), `{call.cmd} <n>` for more"]
        channel = call.channel

        async def report(text):
            await self.reply(channel, text)

        maintenance.start_practice(report, count)
        limit = maintenance.pause_min
        until = f"max {limit:g} min" if limit > 0 else "until it's done"
        each = max(1, int(self.cfg.PRACTICE_REPLIES))
        return [f"**practice** {count} chats, {each} tries each · chat paused ({until}) · `{call.cmd} stop` to end"]

    async def _maintenance(self, call):
        maintenance, word = self.app.maintenance, call.rest.strip().lower()
        if word in ("stop", "cancel", "off"):
            return [maintenance.stop()]
        if word in ("status", "st") or maintenance.running:
            return [maintenance.report()]
        channel = call.channel

        async def report(text):
            await self.reply(channel, text)

        todo = maintenance.start(report, servers=word in ("servers", "full", "all"))
        jobs = [
            f"{todo['waiting']} jobs" if todo["waiting"] else "",
            f"notes for {len(todo['people'])}" if todo["people"] else "",
            f"{len(todo['guilds'])} servers" if todo["guilds"] else "",
        ]
        listed = ", ".join(j for j in jobs if j) or "nothing queued, just saving"
        limit = maintenance.pause_min
        until = f"max {limit:g} min" if limit > 0 else "until it's done"
        return [f"**maintenance** {listed} · chat paused ({until}) · `{call.cmd} stop` to end"]

    async def _models(self, call):
        return await loaded.describe(self.app)

    async def _help(self, call):
        return [help_text(self.cfg.COMMAND_PREFIX, call.rest)]

    async def _shutdown(self, call):
        if self.app.stopping:
            return ["already shutting down"]
        log.info("shutting down (%s)", call.cmd)
        asyncio.get_running_loop().create_task(self.app.shut_down(call.channel))
        busy = self.app._busy_with()
        return ["finishing up, then off" + (f" ({', '.join(busy)})" if busy else "")]

    async def _reload(self, call):
        if self.app.stopping:
            return ["already shutting down"]
        log.info("reloading (%s)", call.cmd)
        self.app.reload_soon()
        return ["meow"]

    async def _tweet(self, call):
        twitter, word = self.app.twitter, call.rest.strip().lower()
        if word in ("on", "off"):
            self.cfg.TWITTER = word == "on"
            self.cfg.save_value("TWITTER", word == "on")
            return [f"twitter {word}" + ("" if twitter.ready or word == "off" else " (no X_ keys in keys.yaml yet)")]
        if word in ("preview", "pv", "test"):
            text = await twitter.write()
            return [f"**preview** {text}" if text else "couldn't write a good one, try again"]
        if word in ("now", "post"):
            if not twitter.ready:
                return ["add the X_ keys to keys.yaml first"]
            if twitter.broken:
                return [twitter.report()]
            tweet_id = await twitter.post()
            return [f"tweeted <https://x.com/i/status/{tweet_id}>" if tweet_id else "couldn't tweet, check the log"]
        return [twitter.listing()]

    async def _body(self, call):
        body, words = self.app.body, call.rest.strip().lower().split()
        if words[:1] == ["reset"]:
            body.reset()
            return [body.report()]
        if words[:1] == ["day"] and len(words) > 1 and words[1].isdigit():
            if not body.cycles:
                return ["she has no cycle (BODY_CYCLE off or HER_GENDER isn't a woman's)"]
            n = int(words[1])
            if not 1 <= n <= int(body.data["length"]) + 2:
                return [f"day 1 to {int(body.data['length']) + 2}"]
            body.set_day(n)
            return [body.report()]
        return [body.report()]

    async def _life(self, call):
        life, text = self.app.life, call.rest.strip()
        if not text:
            head = f"**life story** {len(life.entries)} facts · `{life.path}`" + ("" if life.on else " · LIFE is off")
            topics = ", ".join(e.about for e in life.entries)
            return [head + (f"\n{life.core}" if life.core else "") + (f"\n-# {topics}" if topics else "")]
        picked = await life.relevant(text)
        if not picked:
            return ["nothing in her life story fits that"]
        return [f"**{e.about}** {cut(e.fact, 200)}" for e in picked]

    async def _profile(self, call):
        me = self.app.self_profile
        if call.rest.strip().lower() in ("refresh", "r", "now"):
            await me.refresh()
        note = me.note()
        return me.report() + ([f"-# what she's told: {note}"] if note else ["-# she hasn't read her profile yet"])

    async def _pfp(self, call):
        me = self.app.self_profile
        word, _, rest = call.rest.strip().partition(" ")
        word, rest = word.lower(), rest.strip()
        if not word:
            return me.report()
        if word in ("now", "change", "new", "next"):
            await self.reply(call.channel, f"finding a new picture of {me.character[0] or '...'}...")
            return [await me.change("asked to", forced=True)]
        if word in ("char", "character"):
            name, bar, source = rest.partition("|")
            name, source = name.strip(), source.strip()
            if not name:
                return [f"like `{call.cmd} char onikata kayoko | blue archive`"]
            self.cfg.AVATAR_CHARACTER_NAME = name
            self.cfg.save_value("AVATAR_CHARACTER_NAME", name)
            if bar:
                self.cfg.AVATAR_CHARACTER_SOURCE = source
                self.cfg.save_value("AVATAR_CHARACTER_SOURCE", source)
            got_name, got_source = me.character
            return [f"pfp character: {got_name}" + (f" from {got_source}" if got_source else "")]
        if word == "every":
            try:
                hours = [float(x) for x in rest.replace(",", " ").split()[:2]]
            except ValueError:
                hours = []
            if not hours or min(hours) < 0.5:
                return [f"like `{call.cmd} every 48` or `{call.cmd} every 24 72` (hours, at least 0.5)"]
            value = [hours[0], hours[0]] if len(hours) == 1 else sorted(hours)
            value = [int(h) if h == int(h) else h for h in value]
            self.cfg.AVATAR_EVERY_H = value
            self.cfg.save_value("AVATAR_EVERY_H", value)
            me.schedule()
            return [f"pfp every {value[0]:g}" + (f"-{value[1]:g}" if value[1] != value[0] else "") + "h"]
        if word in ("on", "off"):
            self.cfg.AVATAR_AUTO = word == "on"
            self.cfg.save_value("AVATAR_AUTO", word == "on")
            if word == "on":
                me.schedule()
            return [f"auto pfp {word}"]
        if word == "from" and rest.lower() in ("search", "danbooru"):
            self.cfg.AVATAR_FROM = rest.lower()
            self.cfg.save_value("AVATAR_FROM", rest.lower())
            return [f"pfp source: {rest.lower()}"]
        return [f"`{call.cmd} [now | char <name> | <from> | every <h> [max h] | on | off | from search|danbooru]`"]

    async def _prefix(self, call):
        new = call.rest.strip()
        if not new:
            return [f"prefix is `{self.cfg.COMMAND_PREFIX}`"]
        problem = prefix_problem(new)
        if problem:
            return [problem]
        self.cfg.COMMAND_PREFIX = new
        self.cfg.save_value("COMMAND_PREFIX", new)
        return [f"prefix set to `{new}`"]

    async def _forgetme(self, call):
        return [await self.app.privacy.forget_me(self.app.owner.id)]

    async def _rememberme(self, call):
        return [await self.app.privacy.remember_me(self.app.owner.id)]

    async def _quiet(self, call):
        args = call.rest.split()
        server = next((self.messages.guild(int(a)) for a in args if len(a) >= 15 and a.isdigit()), None)
        rest = [a for a in args if not (len(a) >= 15 and a.isdigit())]
        where = server.name if server is not None else "every server"
        if rest and rest[0].lower() in ("off", "0", "stop"):
            if server is None:
                self.app.away.unquiet_everywhere()
            else:
                self.app.away.unquiet(server.id)
            return [f"unquiet in {where}"]
        mins = int(rest[0]) if rest and rest[0].isdigit() else 30
        self.app.away.quiet(server.id if server is not None else ALL, mins)
        return [f"quiet in {where} for {mins} min"]
