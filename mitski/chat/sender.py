import asyncio
import random
import time

import discord

from mitski.chat import convo, guard, shape, typos
from mitski.chat.patterns import IMAGE_TAG, NO_PINGS, PING_TAG, REACTION_TAG, STICKER_TAG, is_tag
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.metrics import Metrics

log = logs.get("sender")

GONE_OR_INVALID = (10008, 50035, 160002)
TYPING_MAX = 8
LONG_TYPING_MAX = 20
SHOWN_TYPING_MIN = 1.2
SHOWN_TYPING_SHARE = 0.35


class Sender(Component):
    def __init__(self, app):
        super().__init__(app)
        self.last_sent = {}
        self.last_at = {}

    def remember(self, sent, user_id):
        for m in sent:
            self.state.addressed[m.id] = user_id

    def may_ping(self, user):
        return not (
            not self.cfg.PINGS
            or user is None
            or user.id in self.cfg.ignored
            or (self.me and user.id == self.me.id)
            or getattr(user, "bot", False)
        )

    def styled(self, lines, parts, serious, layout, longer=False):
        if parts and layout == shape.BLOCK:
            return [self.app.style.joined(parts, serious)]
        if parts and layout == shape.THREADED:
            return [self.app.style.joined([part], serious) for part in parts]
        out = self.app.style.reply(lines, serious)
        return shape.bubbles(out, self.cfg.MAX_LINES if longer else min(shape.QUICK_MAX, self.cfg.MAX_LINES))

    async def send(
        self,
        channel,
        lines,
        *,
        reply_to=None,
        already_typed=0.0,
        serious=False,
        ping=None,
        ping_end=False,
        people=None,
        reply_ping=None,
        plan=None,
        parts=None,
        layout=shape.QUICK,
        targets=None,
        longer=False,
        owned=None,
        job=None,
        react_to=None,
    ):
        styled = self.styled(lines, parts, serious, layout, longer)
        recent = [uid for _, uid in list(self.state.chan_log.get(channel.id, ()))[-30:]]
        audience = [*recent, *(u.id for u in (people or {}).values()), getattr(ping, "id", None)]
        if reply_to is not None:
            audience.append(reply_to.author.id)
        lines = self.app.policy.clean_lines(styled, channel, minors=self.app.ages.any_minor(audience))
        if len(lines) < len(styled):
            log.warning("held back %d explicit line(s) in %s", len(styled) - len(lines), channel)
            Metrics.event("explicit held back")
        noise = [ln for ln in lines if guard.gibberish(ln) or guard.does_the_work([ln], asked=False)]
        if noise:
            log.warning("held back %d line(s) of gibberish or homework: %s", len(noise), noise)
            Metrics.event("gibberish held back")
            lines = [ln for ln in lines if ln not in noise]
        inside = [ln for ln in lines if guard.internal(ln)]
        if inside:
            log.warning("held back %d line(s) of her own searches, notes or tools: %s", len(inside), inside)
            Metrics.event("internal held back")
            lines = [ln for ln in lines if ln not in inside]
        wrong = [ln for ln in lines if self.app.identity.wrong(ln)]
        if wrong:
            log.warning("held back %d line(s) that got her own age, gender or country wrong: %s", len(wrong), wrong)
            Metrics.event("out of character held back")
            lines = [ln for ln in lines if ln not in wrong]
        clean = self.app.blacklist.clean(lines, str(channel))
        if len(clean) < len(lines):
            Metrics.event("blacklisted held back")
            lines = clean
        kept_targets = []
        if targets and layout == shape.THREADED:
            for text, target in zip(styled, targets, strict=False):
                if len(kept_targets) < len(lines) and lines[len(kept_targets)] == text:
                    kept_targets.append(target)
        out = Outgoing(
            channel,
            reply_to=reply_to,
            anchor=reply_to,
            ping=ping,
            ping_end=ping_end,
            reply_ping=(self.cfg.reply_ping is True) if reply_ping is None else reply_ping,
            decided=plan is None,
            owned=owned,
            job=job,
        )
        if ping is not None and plan is None:
            lines = convo.add_ping(lines, ping.id, ping_end)
            out.allowed.add(ping.id)
            out.ping_done = True
        lines, kept_targets = self._with_held_picture(lines, kept_targets, channel)
        text_lines = [i for i, ln in enumerate(lines) if not is_tag(ln)]
        last_text = text_lines[-1] if text_lines else -1
        pictures = {
            i - 1: m.group(1)
            for i, m in ((i, IMAGE_TAG.fullmatch(ln)) for i, ln in enumerate(lines))
            if m and i > 0 and i - 1 in text_lines
        }
        for i, line in enumerate(lines):
            if self.messages.muted(channel):
                return out.sent
            picture = IMAGE_TAG.fullmatch(line)
            if picture:
                if i - 1 not in pictures:
                    await self._picture(out, picture.group(1))
                continue
            tag = STICKER_TAG.fullmatch(line)
            if tag:
                await self._sticker(out, tag.group(1))
                continue
            reaction = REACTION_TAG.fullmatch(line)
            if reaction:
                await self._reaction(out, react_to or reply_to, reaction.group(1))
                continue
            out.own_target = kept_targets[i] if i < len(kept_targets) else None
            line = self.app.emojis.fix(line, out.guild)
            line, pinged = convo.real_pings(line, people or {}, self.may_ping)
            out.allowed |= {u.id for u in pinged}
            if not line:
                continue
            line, typo = self._maybe_typo(line)
            found = await self.app.images.find(pictures[i], channel) if i in pictures else None
            await self._type(out, line, already_typed, LONG_TYPING_MAX if longer else TYPING_MAX)
            if self.messages.muted(channel) or (not out.decided and not out.apply(plan())):
                return out.sent
            line = out.with_ping(line, is_last=i == last_text)
            await self._post(out, line, found["file"] if found else None)
            if typo is not None:
                self._maybe_fix(out.sent[-1], typo)
        return out.sent

    def _with_held_picture(self, lines, kept_targets, channel):
        images = getattr(self.app, "images", None)
        query = images.held_query(channel) if images is not None else None
        if query is None or any(IMAGE_TAG.fullmatch(ln) for ln in lines):
            return lines, kept_targets
        first = next((i for i, ln in enumerate(lines) if not is_tag(ln)), None)
        at = 0 if first is None else first + 1
        if at <= len(kept_targets):
            kept_targets = [*kept_targets[:at], None, *kept_targets[at:]]
        return [*lines[:at], f"[image: {query}]", *lines[at:]], kept_targets

    def _maybe_typo(self, line):
        if random.random() >= typos.chance(line, self.cfg.TYPO_CHANCE):
            return line, None
        line, typo = typos.add_typo(line, random)
        if typo is not None:
            Metrics.event("typo")
        return line, typo

    def _maybe_fix(self, msg, typo):
        if random.random() >= self.cfg.TYPO_FIX_CHANCE:
            return
        low, high = (list(self.cfg.TYPO_FIX_DELAY) + [3, 12])[:2]
        delay = random.uniform(min(low, high), max(low, high))
        self.app.tasks.spawn(self._fix_typo(msg, typo, delay), name=f"fix-typo-{msg.id}")

    async def _fix_typo(self, msg, typo, delay):
        await asyncio.sleep(delay)
        fixed = typos.fix(msg.content, *typo)
        if fixed is None or self._away(msg.channel):
            return
        latest = self.last_sent.get(msg.channel.id) == msg.id
        try:
            if latest and random.random() < self.cfg.TYPO_STAR_CHANCE:
                await self._star(msg.channel, typo[1])
                how = "with a *"
            else:
                await msg.edit(content=fixed, allowed_mentions=NO_PINGS)
                how = "by editing"
        except discord.HTTPException as e:
            log.info("couldn't fix a typo (%s)", e.text or e.code)
            return
        Metrics.event("typo fixed")
        log.info("fixed a typo %s: %s -> %s", how, *typo)

    async def _star(self, channel, word):
        if not self.messages.instant(channel):
            async with self.app.voice.typing_in(channel):
                await asyncio.sleep(random.uniform(0.4, 1.2))
        msg = await channel.send(typos.star(word, random), allowed_mentions=NO_PINGS)
        self.last_sent[channel.id] = msg.id
        self.state.recent_said[channel.id].append(msg.content)
        Metrics.sent()

    def _away(self, channel):
        guild = getattr(channel, "guild", None)
        return guild is not None and (
            self.app.away.asleep(guild.id) or self.app.away.is_quiet(guild.id) or self.messages.muted(channel)
        )

    async def _sticker(self, out, name):
        sticker = self.app.emojis.find_sticker(out.guild, name)
        if sticker is None or not self.app.policy.fits(out.guild, sticker.name):
            return
        if not self.messages.instant(out.channel):
            await asyncio.sleep(random.uniform(0.6, 1.8))
        if self.messages.muted(out.channel):
            return
        try:
            out.sent.append(await out.channel.send(stickers=[sticker], allowed_mentions=NO_PINGS))
        except discord.HTTPException as e:
            log.warning("sticker failed: %s", e)

    async def _picture(self, out, query):
        found = await self.app.images.find(query, out.channel)
        if found is None or self.messages.muted(out.channel):
            return
        if not self.messages.instant(out.channel):
            await asyncio.sleep(random.uniform(0.6, 1.6))
        try:
            msg = await out.channel.send(file=found["file"], allowed_mentions=NO_PINGS)
        except discord.HTTPException as e:
            log.warning("picture failed: %s", e)
            return
        out.sent.append(msg)
        self.last_sent[out.channel.id] = msg.id
        self.last_at[out.channel.id] = time.monotonic()

    async def _reaction(self, out, msg, text):
        if msg is None or (self.me and msg.author.id == self.me.id):
            return
        if not self.messages.instant(out.channel):
            await asyncio.sleep(random.uniform(0.4, 1.2))
        if not self.messages.muted(out.channel):
            await self.app.reactions.written(msg, text)

    async def _type(self, out, line, already_typed, longest=None):
        if self.messages.instant(out.channel):
            return
        longest = TYPING_MAX if longest is None else longest
        seconds = min(len(line) / (self.cfg.TYPING_CPS * random.uniform(0.8, 1.2)), longest) + random.uniform(0.2, 0.8)
        if not out.sent:
            seconds = max(min(seconds, max(SHOWN_TYPING_MIN, seconds * SHOWN_TYPING_SHARE)), seconds - already_typed)
        else:
            await asyncio.sleep(random.uniform(0.4, 1.5))
        if seconds > 0:
            async with self.app.voice.typing_in(out.channel):
                await asyncio.sleep(seconds)

    async def _post(self, out, line, file=None):
        ids = [int(x) for x in dict.fromkeys(PING_TAG.findall(line)) if int(x) in out.allowed]
        mentions = (
            discord.AllowedMentions(
                everyone=False, roles=False, replied_user=False, users=[discord.Object(x) for x in ids]
            )
            if ids
            else NO_PINGS
        )
        target = out.reply_to if not out.sent else None
        if out.sent and out.anchor is not None and self.others_since(out.channel, out.sent[-1].id):
            target = out.anchor
        if out.own_target is not None:
            own, opens_it = out.own_target
            target = own if opens_it or self.others_since(out.channel, out.sent[-1].id) else None
        if target is not None and not out.owns(target):
            log.error(
                "reply #%s was about to reply to %s's message %s, which it wasn't written for: sending it plain",
                out.job,
                target.author,
                target.id,
            )
            Metrics.event("wrong target blocked")
            target = None
        msg = None
        if target is not None:
            try:
                msg = await target.reply(
                    line,
                    mention_author=bool(out.reply_ping) and not out.sent,
                    allowed_mentions=mentions,
                    **({"file": file} if file is not None else {}),
                )
            except discord.HTTPException as e:
                if e.code not in GONE_OR_INVALID:
                    raise
                log.warning("couldn't reply to %s's message (%s), sending it plain", target.author, e.text or e.code)
                if file is not None:
                    file.reset()
        if msg is None:
            msg = await out.channel.send(
                line, allowed_mentions=mentions, **({"file": file} if file is not None else {})
            )
        out.sent.append(msg)
        self.last_sent[out.channel.id] = msg.id
        self.last_at[out.channel.id] = time.monotonic()
        self.app.reacted.sent(msg.id, out.channel.id, line)
        Metrics.sent()
        self.state.recent_said[out.channel.id].append(line)
        if out.guild is not None:
            self.state.her_spoke[out.guild.id] = (out.channel, time.time())

    def others_since(self, channel, msg_id):
        me = self.me.id
        return any(mid > msg_id and uid != me for mid, uid in self.state.chan_log.get(channel.id, ()))


class Outgoing:
    def __init__(self, channel, reply_to, anchor, ping, ping_end, reply_ping, decided, owned=None, job=None):
        self.owned = owned
        self.job = job
        self.channel = channel
        self.guild = getattr(channel, "guild", None)
        self.reply_to = reply_to
        self.anchor = anchor
        self.ping = ping
        self.ping_end = ping_end
        self.reply_ping = reply_ping
        self.decided = decided
        self.ping_done = False
        self.own_target = None
        self.allowed = set()
        self.sent = []

    def apply(self, delivery):
        self.decided = True
        if delivery is None:
            return False
        self.reply_to = delivery.msg if delivery.kind == "reply" else None
        self.anchor = delivery.msg
        self.ping = delivery.user if delivery.kind == "ping" else None
        self.ping_end = delivery.at_end
        if delivery.reply_ping is not None:
            self.reply_ping = delivery.reply_ping
        return True

    def owns(self, msg):
        return self.owned is None or msg.id in self.owned

    def may_ping(self, user):
        return self.owned is None or user.id in self.owned.values()

    def with_ping(self, line, is_last):
        if self.ping is None or self.ping_done or (self.ping_end and not is_last):
            return line
        if not self.may_ping(self.ping):
            log.error("reply #%s was about to ping %s, who it wasn't written for: no ping", self.job, self.ping)
            Metrics.event("wrong target blocked")
            self.ping_done = True
            return line
        tag = f"<@{self.ping.id}>"
        if tag not in line:
            line = f"{line} {tag}" if self.ping_end else f"{tag} {line}"
        self.allowed.add(self.ping.id)
        self.ping_done = True
        return line
