import asyncio
import random
import re
import time
from collections import Counter

import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("servers")

FACTS_MAX = 25
IN_PROMPT = 8
MIN_GAP_SEC = 6 * 3600
READ_MSGS = 120
CHAT_CHARS = 9000
SCHEMA = {
    "type": "object",
    "properties": {
        "new_facts": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 140}},
        "wrong": {"type": "array", "maxItems": 5, "items": {"type": "integer"}},
    },
    "required": ["new_facts", "wrong"],
    "additionalProperties": False,
}

# studying a server: rules and announcement channels are read properly, every other channel only skimmed
RULES_WORDS = re.compile(r"rule|guideline|info|welcome|faq|read[-_ ]?me|start[-_ ]?here|about|important", re.I)
NEWS_WORDS = re.compile(r"announce|news|update|event|changelog", re.I)
IMPORTANT_MAX = 3
IMPORTANT_MSGS = 15
IMPORTANT_CHARS = 2400
IMPORTANT_LINE = 600
SKIM_MAX = 10
SKIM_MSGS = 8
SKIM_CHARS = 600
SKIM_LINE = 150
PINS = 5
PINS_CHARS = 1500
# a pause between channels, so reading a whole server doesn't look like a scraper
PACE_SEC = (2.0, 5.0)
RULES_MAX = 12
RULES_IN_PROMPT = 6
CHANNELS_MAX = 20
STUDY_TOKENS = 900
STUDY_SCHEMA = {
    "type": "object",
    "properties": {
        "rules": {"type": "array", "maxItems": RULES_MAX, "items": {"type": "string", "maxLength": 160}},
        "channels": {
            "type": "array",
            "maxItems": SKIM_MAX + IMPORTANT_MAX,
            "items": {
                "type": "object",
                "properties": {
                    "channel": {"type": "string", "maxLength": 60},
                    "about": {"type": "string", "maxLength": 100},
                },
                "required": ["channel", "about"],
                "additionalProperties": False,
            },
        },
        "new_facts": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 140}},
    },
    "required": ["rules", "channels", "new_facts"],
    "additionalProperties": False,
}
NOT_TEXT = tuple(
    getattr(discord, name)
    for name in ("VoiceChannel", "StageChannel", "ForumChannel", "CategoryChannel")
    if hasattr(discord, name)
)


def text_channel(c):
    return bool(getattr(c, "name", None)) and callable(getattr(c, "history", None)) and not isinstance(c, NOT_TEXT)


def embed_text(m):
    out = []
    for e in getattr(m, "embeds", None) or []:
        author = getattr(getattr(e, "author", None), "name", None)
        out += [str(x) for x in (author, getattr(e, "title", None), getattr(e, "description", None)) if x]
        for f in getattr(e, "fields", None) or []:
            out.append(f"{getattr(f, 'name', '')}: {getattr(f, 'value', '')}".strip(": "))
        footer = getattr(getattr(e, "footer", None), "text", None)
        if footer:
            out.append(str(footer))
    return " ".join(out)


class ServerNotes(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("servers.json"))
        self.data = {}
        self.heard = Counter()
        self.running = set()
        self.studying = set()

    def load(self):
        self.data = self.file.load()
        found, changed = self.memory.machinery, False
        for entry in self.data.values():
            if not isinstance(entry, dict):
                continue
            for key in ("facts", "rules"):
                if key in entry and found.hits(entry[key]):
                    entry[key] = [x for x in entry[key] if not found.hits(x)]
                    changed = True
            if found.hits(entry.get("channels") or {}):
                entry["channels"] = {k: c for k, c in entry["channels"].items() if not found.hits(c)}
                changed = True
        if changed:
            log.info("removed server notes about her being an ai or how she's made")
            self.file.save(self.data)

    def entry(self, guild_or_id):
        return self.data.get(str(getattr(guild_or_id, "id", guild_or_id))) or {}

    def facts(self, guild):
        return self.entry(guild).get("facts") or []

    def blurb(self, guild, channel=None):
        if not self.cfg.SERVER_NOTES:
            return ""
        entry = self.entry(guild)
        parts = []
        facts = (entry.get("facts") or [])[-IN_PROMPT:]
        if facts:
            parts.append(
                say("memory.server_known", name=guild.name)
                + " "
                + "; ".join(f["text"].rstrip(".") for f in facts)
                + "."
            )
        rules = (entry.get("rules") or [])[:RULES_IN_PROMPT]
        if rules:
            parts.append(say("memory.server_rules", rules="; ".join(r.rstrip(".") for r in rules)))
        here = (entry.get("channels") or {}).get(str(getattr(channel, "id", "")))
        if here and here.get("about"):
            parts.append(
                say(
                    "memory.server_channel",
                    channel=here.get("name") or getattr(channel, "name", ""),
                    about=here["about"],
                )
            )
        return " ".join(parts)

    def heard_in(self, msg):
        guild = getattr(msg, "guild", None)
        if not self.cfg.SERVER_NOTES or guild is None:
            return
        self._maybe_study(guild)
        if guild.id in self.running:
            return
        self.heard[guild.id] += 1
        entry = self.entry(guild)
        due = self.heard[guild.id] >= self.cfg.SERVER_NOTES_EVERY or not entry
        if due and time.time() - entry.get("at", 0) >= MIN_GAP_SEC and self.heard[guild.id] >= 20:
            self.heard[guild.id] = 0
            self.running.add(guild.id)
            channel = msg.channel
            self.app.downtime.later(
                f"server-notes-{guild.id}",
                lambda: self.update(guild, channel),
                f"server notes for {guild.name}",
                {"kind": "server-notes", "guild": guild.id, "channel": channel.id},
            )

    def _maybe_study(self, guild):
        days = float(self.cfg.SERVER_STUDY_DAYS or 0)
        if days <= 0 or guild.id in self.studying:
            return
        if time.time() - self.entry(guild).get("studied", 0) < days * 86400:
            return
        self.studying.add(guild.id)
        self.app.downtime.later(
            f"server-study-{guild.id}",
            lambda: self.study(guild),
            f"looking around {guild.name}",
            {"kind": "server-study", "guild": guild.id},
        )

    def _about(self, guild):
        lines = [f"Server: {guild.name}"]
        if getattr(guild, "description", None):
            lines.append(say("memory.server_description", description=cut(guild.description, 300)))
        count = getattr(guild, "member_count", None) or len(getattr(guild, "members", []) or [])
        if count:
            lines.append(say("memory.server_members", count=count))
        channels = [c for c in getattr(guild, "channels", []) if getattr(c, "name", None) and hasattr(c, "topic")]
        listed = [
            f"#{c.name}" + (f" ({cut(c.topic, 100)})" if getattr(c, "topic", None) else "") for c in channels[:25]
        ]
        if listed:
            lines.append("Channels: " + ", ".join(listed))
        return "\n".join(lines)

    @gpu.as_job("server notes")
    async def update(self, guild, channel):
        gpu.background()
        try:
            msgs = [m async for m in channel.history(limit=READ_MSGS)][::-1]
            me = self.me.id if self.me else None
            chat, size = [], 0
            for m in reversed(msgs):
                text = self.messages.text(m)
                if not text or (m.author.bot and m.author.id != me) or self.memory.machinery.found(text):
                    continue
                who = "you" if m.author.id == me else self.messages.call(m.author)
                line = f"{who}: {cut(text, 220)}"
                size += len(line) + 1
                if size > CHAT_CHARS:
                    break
                chat.insert(0, line)
            facts = self.facts(guild)
            known = "\n".join(f"{i}. {f['text']}" for i, f in enumerate(facts, 1)) or "(nothing yet)"
            out = await self.app.helper.ask_json(
                wording("memory.server_notes_system"),
                (
                    say(
                        "memory.server_notes",
                        about=self._about(guild),
                        known=known,
                        channel=getattr(channel, "name", "?"),
                    )
                    + "\n"
                )
                + "\n".join(chat)
                + ("\n\n" + wording("memory.server_notes_task")),
                SCHEMA,
                500,
            )
            out = self.memory.machinery.scrub(out) if isinstance(out, dict) else out
            if not out:
                return
            changes = []
            wrong = {int(i) for i in out.get("wrong") or [] if isinstance(i, int)}
            kept = [f for i, f in enumerate(facts, 1) if i not in wrong]
            if len(kept) < len(facts):
                changes.append(f"- {len(facts) - len(kept)} out of date")
            kept = self._add_facts(kept, out.get("new_facts"), changes)
            self._save(guild, facts=kept[-FACTS_MAX:], at=time.time())
            await self._report(guild, changes)
        except Exception:
            log.warning("server notes for %s failed", getattr(guild, "name", guild), exc_info=True)
        finally:
            self.running.discard(guild.id)

    def _add_facts(self, kept, new, changes):
        her = self.messages.own_names()
        have = {f["text"].lower() for f in kept}
        for text in new or []:
            text = cut(str(text).strip(), 140)
            if text and text.lower() not in have and not any(n and n.lower() in text.lower() for n in her):
                kept.append({"text": text, "t": time.time()})
                have.add(text.lower())
                changes.append(f"+ {text}")
        return kept

    def _save(self, guild, **fields):
        entry = dict(self.entry(guild))
        entry.update(fields, name=guild.name)
        self.data[str(guild.id)] = entry
        self.file.save(self.data)

    async def _report(self, guild, changes):
        if changes:
            log.info("%s: %s", guild.name, " | ".join(changes))
            await self.app.relay.post(f"**server memory · {guild.name}**\n" + "\n".join(changes))

    def _readable(self, guild, c):
        if not text_channel(c):
            return False
        is_nsfw = getattr(c, "is_nsfw", None)
        if callable(is_nsfw) and is_nsfw():
            return False
        me = getattr(guild, "me", None)
        perms = c.permissions_for(me) if me is not None and callable(getattr(c, "permissions_for", None)) else None
        return perms is None or (perms.read_messages and perms.read_message_history)

    def _pick(self, guild):
        readable = [c for c in getattr(guild, "channels", []) if self._readable(guild, c)]
        marked = {getattr(guild, a, None) for a in ("rules_channel", "public_updates_channel")} - {None}
        important = [c for c in readable if c in marked or RULES_WORDS.search(c.name) or NEWS_WORDS.search(c.name)]
        important = sorted(important, key=lambda c: (c not in marked, not RULES_WORDS.search(c.name)))[:IMPORTANT_MAX]
        rest = [c for c in readable if c not in important]
        rest.sort(key=lambda c: -(getattr(c, "last_message_id", None) or 0))
        return important, rest[:SKIM_MAX]

    def _line(self, m, limit, bots):
        me = self.me.id if self.me else None
        author = m.author
        if author.id in self.cfg.ignored or self.memory.opted_out(author):
            return None
        if getattr(author, "bot", False) and not bots:
            return None
        text = " ".join(x for x in (self.messages.text(m), embed_text(m) if bots else "") if x).strip()
        if not text or self.memory.machinery.found(text):
            return None
        who = "you" if author.id == me else self.messages.call(author)
        return f"{who}: {cut(text, limit)}"

    # pinned messages are what a server wants people to see (rules, info, links), often posted by a bot, so they're
    # read in every channel she looks at, bots and embeds included
    async def _pinned(self, c):
        pins = getattr(c, "pins", None)
        if not callable(pins):
            return []
        try:
            got = pins(limit=PINS)
            msgs = [m async for m in got] if hasattr(got, "__aiter__") else list(await got)
        except (discord.HTTPException, TypeError, AttributeError):
            return []
        out, size = [], 0
        for m in msgs[:PINS]:
            line = self._line(m, IMPORTANT_LINE, bots=True)
            if not line:
                continue
            size += len(line)
            if size > PINS_CHARS:
                break
            out.append(line)
        return out

    async def _read(self, c, important):
        rules_like = important and RULES_WORDS.search(c.name)
        limit, line, budget = (
            (IMPORTANT_MSGS, IMPORTANT_LINE, IMPORTANT_CHARS) if important else (SKIM_MSGS, SKIM_LINE, SKIM_CHARS)
        )
        try:
            msgs = [m async for m in c.history(limit=limit, oldest_first=bool(rules_like))]
        except (discord.Forbidden, discord.NotFound):
            return []
        if not rules_like:
            msgs = msgs[::-1]
        out, size = [], 0
        for m in msgs:
            text = self._line(m, line, bots=important)
            if not text:
                continue
            size += len(text) + 1
            if size > budget:
                break
            out.append(text)
        return out

    @gpu.as_job("server study")
    async def study(self, guild):
        gpu.background()
        try:
            important, skim = self._pick(guild)
            read, names = [], {}
            for c in important + skim:
                lines = await self._read(c, c in important)
                pinned = [ln for ln in await self._pinned(c) if ln not in lines]
                lines = [f"(pinned) {ln}" for ln in pinned] + lines
                names[c.name.lower()] = c
                topic = f" ({cut(c.topic, 100)})" if getattr(c, "topic", None) else ""
                kind = wording("memory.server_study_read") if c in important else wording("memory.server_study_skimmed")
                read.append(f"#{c.name}{topic}, {kind}:\n" + ("\n".join(lines) or "(nothing)"))
                await asyncio.sleep(random.uniform(*PACE_SEC))
            if not read:
                self._save(guild, studied=time.time())
                return []
            entry = self.entry(guild)
            known = "\n".join(f"- {r}" for r in entry.get("rules") or []) or "(none yet)"
            facts = "\n".join(f"- {f['text']}" for f in entry.get("facts") or []) or "(nothing yet)"
            out = await self.app.helper.ask_json(
                wording("memory.server_notes_system"),
                say("memory.server_study", about=self._about(guild), rules=known, facts=facts)
                + "\n\n"
                + "\n\n".join(read)
                + "\n\n"
                + wording("memory.server_study_task"),
                STUDY_SCHEMA,
                STUDY_TOKENS,
            )
            out = self.memory.machinery.scrub(out) if isinstance(out, dict) else out
            if not out:
                return []
            return await self._learn(guild, out, names)
        except Exception:
            log.warning("looking around %s failed", getattr(guild, "name", guild), exc_info=True)
            return []
        finally:
            self.studying.discard(guild.id)

    # the rules she read replace the old ones, an empty answer keeps them (a skim can miss the rules channel)
    async def _learn(self, guild, out, names):
        entry, changes = self.entry(guild), []
        old = entry.get("rules") or []
        rules = [cut(str(r).strip(), 160) for r in out.get("rules") or [] if str(r).strip()][:RULES_MAX] or old
        if rules != old:
            changes.append(f"rules: {len(rules)}" + (f" (were {len(old)})" if old else ""))
        channels = dict(entry.get("channels") or {})
        for item in out.get("channels") or []:
            c = names.get(str(item.get("channel", "")).lstrip("#").strip().lower())
            about = cut(str(item.get("about", "")).strip(), 100)
            if c is not None and about:
                channels[str(c.id)] = {"name": c.name, "about": about}
        live = {str(c.id) for c in getattr(guild, "channels", [])}
        channels = {k: v for k, v in channels.items() if k in live or not live}
        if len(channels) > CHANNELS_MAX:
            channels = dict(list(channels.items())[-CHANNELS_MAX:])
        learnt = len(set(channels) - set(entry.get("channels") or {}))
        if learnt:
            changes.append(f"+ what {learnt} channel(s) are for")
        facts = self._add_facts(list(entry.get("facts") or []), out.get("new_facts"), changes)[-FACTS_MAX:]
        self._save(guild, rules=rules, channels=channels, facts=facts, studied=time.time())
        await self._report(guild, changes)
        return changes

    def lookup(self, word):
        word = str(word or "").strip()
        if not re.fullmatch(r"\d{15,21}", word):
            return None
        guild = self.messages.guild(int(word))
        if guild is not None:
            return guild.id
        return int(word) if word in self.data else None

    def describe(self, gid):
        entry = self.entry(gid)
        guild = self.messages.guild(gid)
        name = getattr(guild, "name", None) or entry.get("name") or str(gid)
        studied = entry.get("studied")
        when = f"looked around {self._ago(studied)}" if studied else "not looked around yet"
        lines = [f"**{name}** (server `{gid}`) · {when}"]
        rules = entry.get("rules") or []
        lines.append("**rules**" if rules else "**rules** none")
        lines += [f"`R{i}` {r}" for i, r in enumerate(rules, 1)]
        channels = entry.get("channels") or {}
        if channels:
            lines.append("**channels**")
            lines += [f"#{c.get('name', '?')}: {c.get('about', '')}" for c in channels.values()]
        facts = entry.get("facts") or []
        lines.append("**notes**" if facts else "**notes** none")
        lines += [f"`N{i}` {f['text']}" for i, f in enumerate(facts, 1)]
        return "\n".join(lines)

    @staticmethod
    def _ago(t):
        hours = (time.time() - t) / 3600
        return f"{hours:.0f}h ago" if hours < 48 else f"{hours / 24:.0f} days ago"

    def forget(self, gid, what):
        entry = self.entry(gid)
        if not entry:
            return []
        if what.strip().lower() == "all":
            self.data.pop(str(gid), None)
            self.file.save(self.data)
            return [f"forgot everything about {entry.get('name', gid)}"]
        changes = []
        for kind, key in (("R", "rules"), ("N", "facts")):
            items = list(entry.get(key) or [])
            gone = {int(i) for i in re.findall(kind + r"\s*(\d+)", what, re.I)}
            if gone:
                for i in sorted(gone, reverse=True):
                    if 1 <= i <= len(items):
                        item = items.pop(i - 1)
                        changes.append(f"- {kind}{i} {item['text'] if isinstance(item, dict) else item}")
                entry[key] = items
        if changes:
            self.data[str(gid)] = entry
            self.file.save(self.data)
        return changes
