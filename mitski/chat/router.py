import random
import time

import discord

from mitski.admin import own_sends
from mitski.admin.registry import parse
from mitski.chat.messages import NORMAL_TYPES, short_name
from mitski.core import logs
from mitski.core.component import Component

log = logs.get("router")


class MessageRouter(Component):
    async def route(self, msg):
        if msg.guild is not None and self.messages.allowed_channel(msg.channel):
            self.state.chan_log[msg.channel.id].append((msg.id, msg.author.id))
            self.app.turnlog.saw(msg)
        if self._worth_keeping(msg):
            self.app.chatlog.keep(msg)
        if self._typed_by_hand(msg):
            await self.app.admin.dispatch(msg)
            return
        if not self._from_a_person(msg):
            return
        if await self.app.admin.dispatch(msg):
            return
        if self.app.stopping:
            return
        if self.cfg.LOG_CHANNEL and msg.channel.id == self.cfg.LOG_CHANNEL:
            return
        is_dm = isinstance(msg.channel, discord.DMChannel)
        if is_dm or self.messages.allowed_channel(msg.channel):
            self.app.activity.note("messages")
        if is_dm:
            self.state.dm_unanswered.discard(msg.author.id)
            self.app.voice.heard_in_dm(msg)
            self._reply(msg, "dm")
            return
        self.app.emojis.index_message(msg)
        if self.messages.allowed_channel(msg.channel):
            await self._channel_message(msg)

    def _worth_keeping(self, msg):
        if self.cfg.LOG_CHANNEL and msg.channel.id == self.cfg.LOG_CHANNEL:
            return False
        if not (isinstance(msg.channel, discord.DMChannel) or self.messages.allowed_channel(msg.channel)):
            return False
        return self.messages.usable(msg)

    def _typed_by_hand(self, msg):
        if not self.cfg.MITSKI_SELF_COMMANDS or self.me is None or msg.author.id != self.me.id:
            return False
        if msg.type not in NORMAL_TYPES or msg.id in self.state.command_replies or own_sends.sent_by_us(msg):
            return False
        return parse(msg.content, self.cfg.COMMAND_PREFIX) is not None

    def _from_a_person(self, msg):
        author = msg.author
        if author.bot or msg.type not in NORMAL_TYPES or author.id in self.cfg.ignored:
            return False
        return self.me is not None and author.id != self.me.id

    def catch_up(self, msg, age):
        self.app.pipeline.missed[msg.id] = age
        self._reply(msg, "dm")

    def _reply(self, msg, mode):
        self.memory.touch(msg.author, msg.content)
        self.app.feelings.heard(msg, aimed=mode == "dm" or self.app.addressing.aimed_at_her(msg))
        self.app.ages.look_up(msg.author)
        self.app.pipeline.queue(msg.channel, mode, msg)

    async def _channel_message(self, msg):
        cid, author = msg.channel.id, msg.author
        self.app.ages.check_member(author)
        self.state.activity[cid].append(time.monotonic())
        self.state.known_names[msg.guild.id].update({short_name(author).lower(), author.name.lower()})
        self.app.servers.heard_in(msg)
        if not await self._past_away_gate(msg):
            return
        if cid not in self.state.threshold_base:
            self.app.ambient.new_threshold(cid)
        addressing = self.app.addressing
        to_her = addressing.talks_to_her(msg)
        self.app.voice.heard(msg, to_her=to_her or addressing.is_engaged(cid, author.id))
        if to_her:
            addressing.engage(cid, author.id, refill=True)
            self._reply(msg, "direct")
            return
        key = (cid, author.id)
        waiting = key in self.state.waiting
        if (waiting and not addressing.for_someone_else(msg)) or (not waiting and addressing.is_follow_up(msg)):
            self._reply(msg, "direct")
            return
        self._overheard(msg, key)

    async def _past_away_gate(self, msg):
        return not self.app.away.state(msg.guild.id)

    def _overheard(self, msg, key):
        cid = msg.channel.id
        self.state.last_msg_time[key] = time.monotonic()
        self.state.msg_count[cid] += 1
        self.memory.overheard(msg.author, msg.content, msg.channel)
        if self.app.thoughts.on:
            self.app.thoughts.heard(msg)
        elif self.app.ambient.should_join(cid):
            self.app.pipeline.join_in(msg.channel, msg)
            return
        if (
            self.cfg.REACTIONS
            and self.app.routine.free_in(getattr(msg.guild, "id", None))
            and random.random() < self.cfg.AMBIENT_REACT_CHANCE
        ):
            self.app.tasks.spawn(self.app.reactions.ambient(msg), name=f"ambient-react-{msg.id}")

    def typing(self, channel, user):
        if user.id not in self.cfg.ignored:
            self.state.last_typing[(channel.id, user.id)] = time.monotonic()

    def reaction(self, payload):
        self.app.reacted.added(payload)
        if payload.guild_id is None or not payload.emoji.is_custom_emoji():
            return
        if (self.me and payload.user_id == self.me.id) or payload.user_id in self.cfg.ignored:
            return
        guild = self.app.get_guild(payload.guild_id)
        if guild and any(e.id == payload.emoji.id for e in guild.emojis):
            self.app.emojis.bump(payload.guild_id, "emoji", payload.emoji.name)
