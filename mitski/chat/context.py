import time
from dataclasses import dataclass, field
from datetime import timedelta

import discord

from mitski.chat.messages import short_name
from mitski.core import logs
from mitski.core.collections import BoundedDict
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording

HISTORY_FRESH_SEC = 8.0
STICKY_SLACK = 10
QUOTE_CHARS = 50

log = logs.get("context")


@dataclass
class Context:
    turns: list | None
    msgs: list
    target: object
    others: list = field(default_factory=list)
    around: list = field(default_factory=list)

    @property
    def everything(self):
        return list(self.msgs) + list(self.around)


class ContextBuilder(Component):
    def __init__(self, app):
        super().__init__(app)
        self.fetched = {}
        self.anchors = BoundedDict(500)

    @property
    def pool(self):
        return self.cfg.CONTEXT_MSGS + STICKY_SLACK

    def sticky(self, key, msgs):
        n = self.cfg.CONTEXT_MSGS
        anchor = self.anchors.get(key)
        if anchor is not None and any(m.id == anchor for m in msgs):
            kept = [m for m in msgs if m.id >= anchor]
            if len(kept) <= n + STICKY_SLACK:
                return kept
        kept = list(msgs)[-n:]
        if kept:
            self.anchors[key] = kept[0].id
        return kept

    async def recent_history(self, channel, limit):
        now = time.monotonic()
        newest = getattr(channel, "last_message_id", None)
        hit = self.fetched.get(channel.id)
        if (
            hit is not None
            and newest is not None
            and now - hit[0] < HISTORY_FRESH_SEC
            and hit[2] >= limit
            and hit[1]
            and hit[1][0].id >= newest
        ):
            return hit[1][:limit]
        msgs = [m async for m in channel.history(limit=limit)]
        if newest is not None:
            self.fetched[channel.id] = (now, msgs, limit)
            if len(self.fetched) > 200:
                self.fetched.pop(next(iter(self.fetched)))
        return msgs

    async def chat_with(self, user, channel):
        if isinstance(channel, discord.DMChannel):
            msgs = [m async for m in channel.history(limit=60)]
            return list(reversed([m for m in msgs if self.messages.usable(m)]))
        history = [m for m in [m async for m in channel.history(limit=150)] if self.messages.usable(m)]
        theirs = {m.id for m in history if m.author.id == user.id}
        replied_to = {m.reference.message_id for m in history if m.author.id == user.id and m.reference}
        picked = [
            m
            for m in history
            if m.id in theirs
            or m.id in replied_to
            or self.part_of_convo(m, user.id)
            or (m.reference is not None and m.reference.message_id in theirs)
        ]
        return sorted(picked, key=lambda m: m.id)[-60:]

    async def history(self, channel, limit=400):
        return [m async for m in channel.history(limit=limit) if self.messages.usable(m)]

    def within_gap(self, msgs):
        kept = []
        for m in msgs:
            if kept and kept[-1].created_at - m.created_at > self.cfg.context_gap:
                break
            kept.append(m)
        return kept

    def to_turns(self, msgs, keep_opener=False, need_user_last=True, names=False):
        turns = []
        by_id = {m.id: m for m in msgs}
        for i, m in enumerate(msgs):
            role = "assistant" if m.author.id == self.me.id else "user"
            text = self.messages.text(m)
            if role == "user" and names:
                note = self._reply_note(m, msgs, i, by_id)
                text = f"{self.messages.call(m.author)}{note}: {text}"
            if turns and turns[-1][0] == role:
                turns[-1][1] += "\n" + text
            else:
                turns.append([role, text])
        if turns and turns[0][0] == "assistant":
            if keep_opener:
                turns.insert(0, ["user", ""])
            else:
                while turns and turns[0][0] == "assistant":
                    turns.pop(0)
        if not turns:
            return None
        if need_user_last and turns[-1][0] != "user":
            return None
        return turns

    def _reply_note(self, m, msgs, i, by_id):
        ref = m.reference.message_id if m.reference else self.app.threads.parent_id(m.id)
        if not ref or (i > 0 and msgs[i - 1].id == ref):
            return ""
        parent = by_id.get(ref)
        if parent is None and m.reference is not None and isinstance(m.reference.resolved, discord.Message):
            parent = m.reference.resolved
        if parent is None or parent.author.id == m.author.id:
            return ""
        if parent.author.id in self.cfg.ignored:
            return " " + wording("chat.replying_to_someone")
        at = next((k for k, x in enumerate(msgs) if x.id == parent.id), None)
        # a few lines back, it says which message, not just whose
        quote = cut(self.messages.text(parent), QUOTE_CHARS) if at is not None and i - at > 2 else ""
        if parent.author.id == self.me.id:
            return " " + (say("chat.replying_to_you_quote", quote=quote) if quote else wording("chat.replying_to_you"))
        name = self.messages.call(parent.author)
        return " " + (
            say("chat.replying_to_quote", name=name, quote=quote) if quote else say("chat.replying_to", name=name)
        )

    def part_of_convo(self, m, user_id):
        if m.author.id == user_id:
            return True
        if m.author.id != self.me.id:
            return False
        if m.id in self.state.addressed:
            return self.state.addressed[m.id] == user_id
        ref = m.reference.resolved if m.reference else None
        return isinstance(ref, discord.Message) and ref.author.id == user_id

    async def reply_chain(self, msg):
        chain = []
        current = msg
        for _ in range(self.cfg.CHAIN_DEPTH):
            ref = current.reference
            if not ref or not ref.message_id:
                break
            parent = ref.resolved if isinstance(ref.resolved, discord.Message) else None
            if parent is None:
                try:
                    parent = await current.channel.fetch_message(ref.message_id)
                except discord.HTTPException:
                    break
            chain.append(parent)
            current = parent
        return chain

    async def thread_with(self, channel, trigger, user_id=None, limit=None):
        user_id = user_id or trigger.author.id
        limit = limit or self.cfg.CONTEXT_MSGS
        history = [m for m in await self.recent_history(channel, 100) if self.messages.usable(m)]
        self.state.last_history[channel.id] = history
        chain = [m for m in await self.reply_chain(trigger) if self.messages.usable(m)] if trigger else []
        ids = {m.id for m in chain}
        if trigger:
            ids.add(trigger.id)
        selected = []
        for m in sorted(history, key=lambda m: m.id):
            ref_id = m.reference.message_id if m.reference else None
            if m.id in ids or self.part_of_convo(m, user_id) or (ref_id is not None and ref_id in ids):
                selected.append(m)
                ids.add(m.id)
        selected = self.within_gap(list(reversed(selected)))[:limit]
        have = {m.id for m in selected}
        selected += [m for m in chain if m.id not in have]
        return sorted(selected, key=lambda m: m.id, reverse=True)[:limit]

    async def build(self, channel, mode, trigger, aim=None):
        target = trigger
        around = []
        if mode == "dm":
            msgs = await self.recent_history(channel, self.pool)
            msgs = list(reversed(self.within_gap([m for m in msgs if self.messages.usable(m)])))
            msgs = self.sticky(channel.id, msgs)
            names = False
        elif mode == "ambient":
            window = await self.recent_history(channel, self.cfg.AMBIENT_MSGS)
            window = list(reversed(self.within_gap([m for m in window if self.messages.usable(m)])))
            aimed = next((m for m in window if aim is not None and m.id == aim), None)
            target = aimed or self.app.ambient.pick_target(window) or trigger
            msgs = [m for m in window if m.id <= target.id]
            around = (
                [m for m in window if m.id > target.id][-self.cfg.MEANWHILE_MSGS :]
                if self.cfg.MEANWHILE_MSGS > 0
                else []
            )
            names = self.cfg.GROUP_NAMES
        else:
            thread = list(reversed(await self.thread_with(channel, trigger, limit=self.pool)))
            msgs = [m for m in thread if m.id <= trigger.id]
            later = [m for m in thread if m.id > trigger.id]
            cutoff = discord.utils.utcnow() - timedelta(minutes=10)
            recent = [m for m in self.state.last_history.get(channel.id, [])[:60] if m.created_at > cutoff]
            if self.cfg.CHANNEL_CONTEXT_MSGS > 0 and not isinstance(channel, discord.DMChannel):
                have = {m.id for m in msgs}
                add = [m for m in recent if m.id < trigger.id and m.id not in have][: self.cfg.CHANNEL_CONTEXT_MSGS]
                if add:
                    msgs = sorted(msgs + add, key=lambda m: m.id)[-self.pool :]
            msgs = self.sticky((channel.id, trigger.author.id), msgs)
            authors = {m.author.id for m in msgs if m.author.id != self.me.id}
            names = self.cfg.GROUP_NAMES and len(authors) > 1
            if self.cfg.MEANWHILE_MSGS > 0:
                have = {m.id for m in msgs}
                since = {m.id: m for m in later + [m for m in recent if m.id > trigger.id]}
                around = sorted(
                    (m for m in since.values() if m.id not in have),
                    key=lambda m: m.id,
                )[-self.cfg.MEANWHILE_MSGS :]
        await self.app.youtube.prefetch(msgs)
        await self.app.links.prefetch(msgs)
        await self.app.music.prefetch(msgs)
        await self.app.vision.prefetch(list(msgs) + around, skip_author=self.me.id)
        others = sorted(
            {
                n
                for m in list(msgs) + around
                if m.author.id != self.me.id
                for n in (short_name(m.author), self.messages.call(m.author))
            }
            | self.messages.speaker_names()
        )
        if names:
            try:
                await self.app.threads.link(msgs)
            except Exception:
                log.debug("untangling the chat didn't work, going without", exc_info=True)
        turns = self.to_turns(msgs, keep_opener=(mode == "dm"), names=names)
        return Context(turns, msgs, target, others, around)
