import asyncio
import time
from types import SimpleNamespace

import yaml

from mitski.chat import pipeline as pipeline_module
from mitski.social.away import Away
from mitski.testing.fakes import FakeChannel, FakeDM, FakeGuild, FakeMessage, settle


def human_pace(world):
    cfg = world.app.cfg
    cfg.READ_DELAY = [1.0, 4.0]
    cfg.READ_CPS = 25
    cfg.TYPING_CPS = 9
    cfg.DEBOUNCE_SEC = 4
    cfg.QUICK_REPLY_CHANCE = 0


def record_sleeps(monkeypatch):
    slept = []
    real = asyncio.sleep

    async def sleep(seconds=0, result=None):
        slept.append(seconds)
        return await real(0, result)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    return slept


async def test_in_a_no_delay_server_she_answers_straight_away_without_typing(world, monkeypatch):
    human_pace(world)
    world.app.cfg.no_delay.add(world.guild.id)
    slept = record_sleeps(monkeypatch)
    world.replies.append("hey whats up")
    start = time.monotonic()
    await world.send(world.people["anna"], "mitski u there?")
    assert world.sent_text() == ["hey whats up"]
    assert world.channel.typed == 0
    assert max(slept, default=0) <= pipeline_module.INSTANT_POLL_SEC
    assert time.monotonic() - start < 3


async def test_everywhere_else_she_still_takes_her_time(world, monkeypatch):
    human_pace(world)
    slept = record_sleeps(monkeypatch)
    world.replies.append("hey whats up")
    await world.send(world.people["anna"], "mitski u there?")
    assert world.sent_text() == ["hey whats up"]
    assert world.channel.typed >= 1
    assert max(slept) >= 1.0


async def test_dms_are_never_instant(world):
    world.app.cfg.no_delay.add(world.guild.id)
    messages = world.app.messages
    assert messages.instant(world.channel)
    assert not messages.instant(FakeDM(world.client, world.people["anna"]))
    assert not messages.instant(FakeChannel(world.client, FakeGuild("elsewhere")))
    assert not messages.instant_in(None)


async def test_busy_chats_dont_slow_her_down_there(world):
    cid = world.channel.id
    now = time.monotonic()
    world.app.state.activity[cid].extend(now - i for i in range(60))
    assert world.app.ambient.busy_factor(cid) > 1.0
    world.app.cfg.no_delay.add(world.guild.id)
    assert world.app.ambient.busy_factor(cid) == 1.0


async def test_her_routine_doesnt_keep_her_busy_or_asleep_there(world, monkeypatch):
    routine = world.app.routine
    busy = SimpleNamespace(level="busy", what="at work", end=None)
    monkeypatch.setattr(routine, "_spell", lambda now=None: busy)
    gid = world.guild.id
    assert routine.spell(guild_id=gid) is busy and not routine.looking(gid)
    world.app.cfg.no_delay.add(gid)
    assert routine.spell(guild_id=gid) is None and routine.looking(gid) and routine.free_in(gid)
    assert routine.spell(guild_id=gid + 1) is busy


def test_she_never_naps_by_herself_there(make_cfg):
    cfg = make_cfg(SLEEP_MODE=True, SLEEP_CHANCE=1.0, SLEEP_CHECK_SEC=3600)
    away = Away(cfg, exclude=set(), instant={42})
    always = SimpleNamespace(random=lambda: 0.0)
    assert away.wants_nap(7, late=False, rng=always)
    assert not away.wants_nap(42, late=False, rng=always)
    assert away.stays_up(42) and not away.stays_up(None)


async def test_the_nodelay_commands_change_it_live_and_in_the_config(world):
    channel = FakeChannel(world.client, world.guild, "her-log")

    async def run(text):
        await world.app.router.route(FakeMessage(channel, world.owner, text))
        await settle(world.app)
        return channel.messages[-1].content

    gid = world.guild.id
    assert "answers as fast as she can in the server" in await run(f"!nodelay {gid}")
    assert gid in world.app.cfg.no_delay
    saved = yaml.safe_load(world.app.cfg.paths.config.read_text(encoding="utf-8"))
    assert saved["DELAY_EXCLUDE"] == [gid]
    assert "the server" in await run("!lnd")
    assert await run(f"!slow {gid}") == f"- takes her time in the server `{gid}` again"
    assert gid not in world.app.cfg.no_delay
    assert "none, she takes her time everywhere" in await run("!listnodelay")
