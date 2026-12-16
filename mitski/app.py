import asyncio
import contextlib
import random
import signal
import sqlite3
import sys
import time

import aiohttp
import discord

from mitski.admin import own_sends
from mitski.admin.commands import AdminCommands
from mitski.admin.relay import RelayLog
from mitski.brain.mind import Mind
from mitski.brain.planner import Brain
from mitski.brain.search import WebSearch
from mitski.brain.tools import Toolbox
from mitski.chat.acks import Acks
from mitski.chat.addressing import Addressing
from mitski.chat.ambient import Ambient
from mitski.chat.blacklist import Blacklist
from mitski.chat.coherence import Coherence
from mitski.chat.context import ContextBuilder
from mitski.chat.drafts import DraftFilter
from mitski.chat.drift import DriftCheck
from mitski.chat.gate import TurnGate
from mitski.chat.messages import MessageView, short_name
from mitski.chat.pace import ReplyPace
from mitski.chat.pipeline import ReplyPipeline
from mitski.chat.policy import ContentPolicy
from mitski.chat.practice import Practice
from mitski.chat.preferences import Preferences
from mitski.chat.review import DraftReview
from mitski.chat.router import MessageRouter
from mitski.chat.sender import Sender
from mitski.chat.situation import Situation
from mitski.chat.state import ChatState
from mitski.chat.style import Style
from mitski.chat.thoughts import InnerThoughts
from mitski.chat.threads import Threads
from mitski.chat.turnlog import TurnLog
from mitski.config.schema import NEEDS_RELOAD
from mitski.core import logs, webproxy
from mitski.core.clock import Clock
from mitski.core.identity import Identity
from mitski.core.metrics import Metrics
from mitski.core.safefetch import SafeFetcher
from mitski.core.tasks import Background
from mitski.dashboard.activity import Activity
from mitski.dashboard.server import Dashboard
from mitski.games.wordle import WordlePlayer
from mitski.llm.client import Breaker, LlamaClient
from mitski.llm.gpu import GpuLock
from mitski.llm.helper import HelperModel
from mitski.media.emojis import Emojis
from mitski.media.extras import Extras
from mitski.media.favorites import FavoriteGifs
from mitski.media.filters import MediaFilter
from mitski.media.images import ImagePoster
from mitski.media.links import LinkReader
from mitski.media.music import Music
from mitski.media.reactions import Reactions
from mitski.media.youtube import YouTube
from mitski.memory.activity import Tracker
from mitski.memory.chatlog import ChatLog
from mitski.memory.downtime import Downtime
from mitski.memory.knowledge import Knowledge
from mitski.memory.life import Life
from mitski.memory.maintenance import Maintenance
from mitski.memory.memory import Memory
from mitski.memory.servers import ServerNotes
from mitski.reminders.scheduler import ReminderScheduler
from mitski.reminders.store import Reminders
from mitski.report import startup_report
from mitski.social.ages import AgeGuard
from mitski.social.avatar import SelfProfile
from mitski.social.away import Away
from mitski.social.blocking import Blocking
from mitski.social.body import Body
from mitski.social.device import Device
from mitski.social.dms import DirectMessages
from mitski.social.feelings import Feelings
from mitski.social.nicknames import ServerNicknames
from mitski.social.owner import Owner
from mitski.social.presence import Profiles
from mitski.social.privacy import PrivacyCommands
from mitski.social.profiles import ProfileReader
from mitski.social.reacted import ReactionsSeen
from mitski.social.routine import Routine
from mitski.social.sleep import SleepCycle
from mitski.social.status import CustomStatus
from mitski.social.twitter import Twitter
from mitski.vision.avatars import ProfilePictures
from mitski.vision.frames import FrameGrabber
from mitski.vision.service import Vision
from mitski.voice.service import Voice

log = logs.get("app")

SAVE_EVERY = 10
SWEEP_EVERY = 600
FINISH_MAX_SEC = 90
FINISH_POLL_SEC = 0.5
HTTP_TIMEOUT = aiohttp.ClientTimeout(total=120)
KEEPALIVE_SEC = 3


def make_client(profiles):
    intents_type = getattr(discord, "Intents", None)
    if intents_type is None:
        return discord.Client()
    intents = intents_type.default()
    intents.message_content = True
    if profiles:
        intents.presences = True
        intents.members = True
    return discord.Client(intents=intents)


STYLE_KEYS = frozenset(
    {"SLANG", "LOWERCASE", "NO_APOSTROPHES", "SPLIT_CHANCE", "STRETCH_CHANCE", "FLAIR_CHANCE", "MAX_LINES"}
)
MEMORY_KEYS = frozenset(
    {
        "MEMORY",
        "MEMORY_NOTES",
        "NOTES_EVERY",
        "NOTES_MIN_GAP",
        "NOTES_IDLE_MIN",
        "NOTES_MAX_PER_HOUR",
        "NOTES_OVERHEAR",
        "NOTES_OVERHEAR_EVERY",
        "FACTS_MAX",
        "FACTS_IN_PROMPT",
        "SELF_NOTES",
        "SELF_MAX",
        "EPISODES_MAX",
        "REFLECT_EVERY",
    }
)
AWAY_KEYS = frozenset(
    {
        "SLEEP_MODE",
        "SLEEP_CHANCE",
        "SLEEP_HOURS",
        "SLEEP_MAX_PER_DAY",
        "SLEEP_NIGHT_BOOST",
        "SLEEP_BYE_CHANCE",
        "SLEEP_CHECK_SEC",
    }
)
REMINDER_KEYS = frozenset({"REMINDERS", "REMINDERS_MAX_PER_USER", "REMINDERS_MAX_DAYS"})


class App:
    def __init__(self, cfg, client=None):
        self.cfg = cfg
        self.client = client or make_client(cfg.PROFILES)
        self.http = None
        self._web = None
        self.web_proxy = webproxy.parse(cfg.WEB_PROXY)
        self.loop = None
        self.started = False
        self.up_since = time.monotonic()
        self.reload_requested = False
        self.stopping = False

        self.clock = Clock(cfg.TIMEZONE)
        self.metrics = Metrics(cfg.METRICS_WINDOW)
        self.tasks = Background(lambda: self.going_down)
        self.gpu = GpuLock(quiet=cfg.BACKGROUND_QUIET_SEC)
        self.state = ChatState(cfg)
        self.tracker = Tracker()
        self.style = Style(cfg)

        self.owner = Owner(cfg)
        own_sends.track()
        self.away = Away(cfg, exclude=cfg.sleep_exclude, instant=cfg.no_delay)
        self.reminders = Reminders(cfg)

        self.llm = LlamaClient(self)
        self.helper = HelperModel(self)
        self.memory = Memory(self)
        self.chatlog = ChatLog(self)
        self.feelings = Feelings(self)
        self.body = Body(self)
        self.activity = Activity()
        self.dashboard = Dashboard(self)
        self.coherence = Coherence(self)
        self.drift = DriftCheck(self)
        self.custom_status = CustomStatus(self)
        self.twitter = Twitter(self)

        self.messages = MessageView(self)
        self.context = ContextBuilder(self)
        self.addressing = Addressing(self)
        self.ambient = Ambient(self)
        self.thoughts = InnerThoughts(self)
        self.gate = TurnGate(self)
        self.threads = Threads(self)
        self.turnlog = TurnLog(self)
        self.preferences = Preferences(self)
        self.practice = Practice(self)
        self.profile_reader = ProfileReader(self)
        self.ages = AgeGuard(self)
        self.policy = ContentPolicy(self)
        self.identity = Identity(cfg)
        self.servers = ServerNotes(self)
        self.knowledge = Knowledge(self)
        self.life = Life(self)
        self.downtime = Downtime(self)
        self.mind = Mind(self)
        self.maintenance = Maintenance(self)
        self.situation = Situation(self)
        self.blacklist = Blacklist(self)
        self.drafts = DraftFilter(self)
        self.review = DraftReview(self)
        self.sender = Sender(self)
        self.pipeline = ReplyPipeline(self)
        self.router = MessageRouter(self)

        self.brain = Brain(self)
        self.search = WebSearch(self)
        self.tools = Toolbox(self)

        self.emojis = Emojis(self)
        self.reactions = Reactions(self)
        self.extras = Extras(self)
        self.media_filter = MediaFilter(self)
        self.pace = ReplyPace(self)
        self.acks = Acks(self)
        self.images = ImagePoster(self)
        self.avatars = ProfilePictures(self)
        self.wordle = WordlePlayer(self)
        self.favorites = FavoriteGifs(self)
        self.youtube = YouTube(self)
        self.fetcher = SafeFetcher(proxy=self.web_proxy)
        self.links = LinkReader(self)
        self.music = Music(self)
        self.vision = Vision(self)
        self.voice = Voice(self)

        self.profiles = Profiles(self)
        self.self_profile = SelfProfile(self)
        self.reacted = ReactionsSeen(self)
        self.blocking = Blocking(self)
        self.dms = DirectMessages(self)
        self.scheduler = ReminderScheduler(self)
        self.sleep = SleepCycle(self)
        self.routine = Routine(self)
        self.device = Device(self)
        self.nicknames = ServerNicknames(self)

        self.relay = RelayLog(self)
        self.admin = AdminCommands(self)
        self.privacy = PrivacyCommands(self)

        self._bind_events()

    @property
    def user(self):
        return self.client.user

    @property
    def guilds(self):
        return self.client.guilds

    def get_channel(self, channel_id):
        return self.client.get_channel(channel_id)

    def get_user(self, user_id):
        return self.client.get_user(user_id)

    def get_guild(self, guild_id):
        return self.client.get_guild(guild_id)

    async def fetch_user(self, user_id):
        return await self.client.fetch_user(user_id)

    async def fetch_channel(self, channel_id):
        return await self.client.fetch_channel(channel_id)

    async def change_presence(self, **kwargs):
        await self.client.change_presence(**kwargs)

    def her_guilds(self):
        return [g for g in self.guilds if any(self.messages.allowed_channel(c) for c in g.channels)]

    def _bind_events(self):
        client = self.client

        @client.event
        async def on_ready():
            await self.ready()

        @client.event
        async def on_message(msg):
            await self.router.route(msg)

        @client.event
        async def on_typing(channel, user, when):
            self.router.typing(channel, user)

        @client.event
        async def on_voice_state_update(member, before, after):
            self.voice.state_update(member, before, after)

        @client.event
        async def on_call_create(call):
            self.voice.call_changed(call)

        @client.event
        async def on_call_update(before, after):
            self.voice.call_changed(after)

        @client.event
        async def on_call_delete(call):
            self.voice.call_ended(call)

        @client.event
        async def on_session_create(session):
            self.device.saw(session, "opened")

        @client.event
        async def on_session_delete(session):
            self.device.saw(session, "closed")

        @client.event
        async def on_relationship_add(relationship):
            self.blocking.relationship(relationship)
            self.dms.friend_request(relationship)

        @client.event
        async def on_relationship_update(before, after):
            self.blocking.relationship(after)
            self.dms.friend_request(after)

        @client.event
        async def on_relationship_remove(relationship):
            self.blocking.unblocked(relationship)

        @client.event
        async def on_presence_update(before, after):
            if after.id not in self.cfg.ignored:
                self.profiles.track(before, after)

        @client.event
        async def on_raw_reaction_add(payload):
            self.router.reaction(payload)

        @client.event
        async def on_raw_reaction_remove(payload):
            self.reacted.removed(payload)

        @client.event
        async def on_modal(modal):
            self.dashboard.gate.modal(modal)

    async def ready(self):
        if self.user.id in self.cfg.ignored:
            self.cfg.ignored.discard(self.user.id)
            log.warning(
                "IGNORE_USERS has her own id (%s) in it, leaving it out. remove it from the config", self.user.id
            )
        if not self.started:
            self.started = True
            await self._start()
        self.blocking.sync()
        self.tasks.spawn(self.blocking.sweep(), name="block-sweep")
        self.dms.accept_pending()
        self.tasks.spawn(self.favorites.refresh(force=True), name="favorite-gifs")
        if not self.cfg.PROFILES:
            for guild in self.guilds:
                self.state.known_names[guild.id].update(
                    n.lower() for m in guild.members for n in (short_name(m), m.name)
                )
        await self.profiles.apply()
        self.memory.check_names()
        self.ages.recheck()
        for line in startup_report(self):
            log.info("%s", line)
        self.device.report()
        status, body = await self.llm.health()
        server = "her model's server" if self.llm.openai else "llama-server"
        if status is None:
            log.error("%s isn't reachable at %s, start it first", server, self.cfg.llm_url)
        else:
            log.info("%s: %s %s", server, status, body.strip()[:200])

    async def _start(self):
        self.http = aiohttp.ClientSession(
            timeout=HTTP_TIMEOUT, connector=aiohttp.TCPConnector(keepalive_timeout=KEEPALIVE_SEC)
        )
        if self.web_proxy:
            self._web = aiohttp.ClientSession(
                timeout=HTTP_TIMEOUT, connector=webproxy.connector(self.web_proxy, keepalive_timeout=KEEPALIVE_SEC)
            )
            self.tasks.spawn(webproxy.check(self._web, self.http, self.web_proxy), name="proxy-check")
        self._load()
        await self.dashboard.start()
        await self.llm.probe()
        await self.vision.check()
        self.voice.check()
        if self.voice.active:
            await self.voice.talk.check()
        for name, loop in (
            ("saver", self._save_loop()),
            ("janitor", self._sweep_loop()),
            ("voice", self.voice.run()),
            ("sleep", self.sleep.run()),
            ("routine", self.routine.run()),
            ("device", self.device.run()),
            ("nicknames", self.nicknames.run()),
            ("mind", self.mind.run()),
            ("feelings", self.feelings.run()),
            ("custom-status", self.custom_status.run()),
            ("twitter", self.twitter.run()),
            ("self-profile", self.self_profile.run()),
            ("wordle", self.wordle.run()),
            ("chat-history", self.chatlog.run()),
            ("downtime", self.downtime.run()),
            ("reminders", self.scheduler.run()),
        ):
            self.tasks.spawn(loop, name=name)
        self.downtime.restore()
        self.tasks.spawn(self.vision.index_stickers(self._sticker_guilds()), name="sticker-index")
        self.tasks.spawn(self.dms.catch_up(), name="dm-catch-up")

    def _load(self):
        self.memory.load()
        self.chatlog.open()
        self.gate.load()
        self.feelings.load()
        self.custom_status.load()
        self.twitter.load()
        self.body.load()
        self.drift.load()
        self.self_profile.load()
        self.policy.load()
        self.media_filter.load()
        self.nicknames.load()
        self.mind.load()
        self.pace.load()
        self.acks.load()
        self.wordle.load()
        self.servers.load()
        self.knowledge.load()
        self.life.load()
        self.ages.load()
        self.owner.load()
        self.away.load(self.owner.data.get("quiet_until", 0))
        self.reminders.load()
        self.emojis.load()
        self.favorites.load()
        self.vision.load()
        for uid in self.cfg.ignored:
            if self.memory.people.pop(str(uid), None) is not None:
                log.info("forgot ignored user %s", uid)

    def _sticker_guilds(self):
        guilds = self.her_guilds()
        if self.emojis.has_nitro():
            guilds += [g for g in self.guilds if g not in guilds and g.stickers]
        return guilds

    async def save(self):
        self.downtime.persist()
        await self.memory.flush()
        self.feelings.save_if_dirty()
        self.vision.save_if_dirty()
        if self.emojis.dirty:
            self.emojis.save()
        if self.mind.dirty:
            self.mind.save()
        self.saved_at = time.time()

    async def _save_loop(self):
        while True:
            await asyncio.sleep(SAVE_EVERY)
            try:
                await self.save()
            except (OSError, sqlite3.Error):
                log.warning("saving failed", exc_info=True)

    async def _sweep_loop(self):
        while True:
            await asyncio.sleep(SWEEP_EVERY * random.uniform(0.9, 1.1))
            removed = self.state.sweep() + self.tracker.sweep()
            self.memory.expire(self.cfg.MEMORY_RETENTION_DAYS)
            if removed:
                log.debug("swept %d stale entries", removed)

    async def shutdown(self):
        await self.dashboard.stop()
        await self.tasks.cancel_all()
        try:
            await self.save()
        except (OSError, sqlite3.Error):
            log.warning("saving on shutdown failed", exc_info=True)
        self.memory.db.close()
        self.chatlog.close()
        await self.fetcher.close()
        if self._web is not None:
            await self._web.close()
        if self.http is not None:
            await self.http.close()

    @property
    def web(self):
        return self._web or self.http

    async def shut_down(self, channel=None):
        if self.stopping:
            return
        self.stopping = True
        log.info("shutting down: finishing what she's in the middle of first")
        started = time.monotonic()
        while self._busy_with() and time.monotonic() - started < FINISH_MAX_SEC:
            await asyncio.sleep(FINISH_POLL_SEC)
        left = self._busy_with()
        if left:
            log.info("stopped waiting after %ds, still: %s", FINISH_MAX_SEC, ", ".join(left))
        if self.voice.vc is not None:
            try:
                await self.voice.leave("shutting down")
            except Exception:
                log.debug("leaving vc on shutdown didn't work", exc_info=True)
        await self.tasks.cancel_all()
        try:
            await self.save()
        except (OSError, sqlite3.Error):
            log.warning("saving before shutting down failed", exc_info=True)
        if channel is not None:
            with contextlib.suppress(discord.HTTPException):
                await channel.send(f"off (up {round((time.monotonic() - self.up_since) / 60)}m)")
        log.info("saved, going offline")
        await self.client.close()

    def _busy_with(self):
        out = []
        replying = sum(1 for lock in self.state.channel_locks.values() if lock.locked())
        if replying:
            out.append(f"{replying} repl{'y' if replying == 1 else 'ies'}")
        if self.memory.running:
            out.append(f"memory notes on {len(self.memory.running)}")
        if self.downtime.working:
            out.append(self.downtime.working)
        return out

    @property
    def going_down(self):
        closed = getattr(getattr(self, "client", None), "is_closed", None)
        return self.stopping or (callable(closed) and bool(closed()))

    def settings_changed(self, key):
        if key in NEEDS_RELOAD:
            return "reload"
        cfg = self.cfg
        if key in STYLE_KEYS:
            self.style = Style(cfg)
        elif key in MEMORY_KEYS:
            self.memory.apply_settings()
        elif key in AWAY_KEYS:
            self.away.apply_settings()
        elif key in REMINDER_KEYS:
            self.reminders.apply_settings()
        elif key == "ROUTINE" or key.startswith("ROUTINE_"):
            self.routine.apply_settings()
        elif key.startswith("HER_"):
            self.identity.__init__(cfg)
        elif key == "NAME_TRIGGERS":
            self.addressing.apply_settings()
        elif key == "OWNER_ID":
            self.owner.id = int(cfg.OWNER_ID or 0)
        elif key == "MEMORY_THINK_TOKENS":
            self.helper.think_tokens = cfg.MEMORY_THINK_TOKENS
        elif key in ("LLM_PAUSE_AFTER", "LLM_PAUSE_SEC"):
            self.llm.breaker = Breaker(cfg.LLM_PAUSE_AFTER, cfg.LLM_PAUSE_SEC)
        elif key in ("VISION_FRAMES", "VISION_MAX_SIDE"):
            self.vision.grabber = FrameGrabber(cfg.VISION_FRAMES, cfg.VISION_MAX_SIDE)
        elif key == "VISION_MAX_MB":
            self.vision.max_bytes = int(cfg.VISION_MAX_MB * 1024 * 1024)
        elif key in ("SEARCH_PROVIDER", "SEARXNG_URL"):
            self.search.provider = self.search._pick_provider()
        elif key == "VOICE_MODE":
            self.voice.check()
        return "now"

    def reload_soon(self, delay=1.5):
        self.reload_requested = True
        loop = asyncio.get_running_loop()
        loop.call_later(delay, lambda: loop.create_task(self.shut_down()))

    def save_from_thread(self, timeout=4.0):
        loop = self.loop
        if loop is None or loop.is_closed() or not self.started:
            return False
        try:
            asyncio.run_coroutine_threadsafe(self.save(), loop).result(timeout)
            log.info("saved everything before closing")
            return True
        except Exception:
            log.warning("the last save before closing didn't finish", exc_info=True)
            return False

    async def run(self):
        self.loop = asyncio.get_running_loop()
        if sys.platform != "win32":
            for sig in (signal.SIGHUP, signal.SIGTERM):
                self.loop.add_signal_handler(sig, lambda: self.loop.create_task(self.client.close()))
        async with self.client:
            try:
                await self.client.start(self.cfg.TOKEN, reconnect=True)
            finally:
                await self.shutdown()
