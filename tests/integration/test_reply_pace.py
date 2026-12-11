import json

from mitski.chat import pipeline
from mitski.chat.pace import short, words
from mitski.chat.pipeline import Reply
from mitski.testing.fakes import FakeChannel, FakeDM, FakeMessage, settle


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


def saved(world):
    return json.loads(world.app.cfg.paths.data_file("reply_pace.json").read_text(encoding="utf-8"))


async def test_a_server_pace_covers_its_channels_and_a_channel_can_have_its_own(world):
    pace = world.app.pace
    out = await command(world, f"!pace 10 {world.guild.id}")
    assert "10 min slower" in out and pace.minutes(world.channel) == 10
    other = FakeChannel(world.client, world.guild, "memes")
    out = await command(world, f"!rp 2.5 {other.id}")
    assert "2.5 min slower" in out
    assert pace.of(other) == (2.5, "channel") and pace.of(world.channel) == (10, "server")
    assert saved(world) == {str(world.guild.id): 10, str(other.id): 2.5}
    out = await command(world, f"!pace default {other.id}")
    assert "back to 10 min slower" in out and pace.of(other) == (10, "server")


async def test_pace_takes_hours_and_negative_minutes_and_stays_in_range(world):
    pace = world.app.pace
    await command(world, f"!pace 1h {world.channel.id}")
    assert pace.minutes(world.channel) == 60
    await command(world, f"!pace 900 {world.channel.id}")
    assert pace.minutes(world.channel) == 120
    await command(world, f"!pace -5 {world.channel.id}")
    assert pace.minutes(world.channel) == -5 and pace.quick(world.channel)
    assert "usage" in await command(world, "!pace 5")


async def test_dms_and_people_get_a_pace_for_their_dm(world):
    anna = world.people["anna"]
    dm = FakeDM(world.client, anna)
    anna.dm_channel = dm
    world.client.private_channels.append(dm)
    out = await command(world, f"!pace 3 {anna.id}")
    assert "3 min slower" in out and world.app.pace.of(dm) == (3, "dm")


async def test_paces_lists_the_default_and_every_place_with_its_own(world):
    world.app.cfg.REPLY_PACE_MIN = 2
    assert "nowhere has a pace of its own" in await command(world, "!paces")
    await command(world, f"!pace -10 {world.guild.id}")
    out = await command(world, "!rpl")
    assert "2 min slower" in out and "`-10m`" in out and world.guild.name in out


async def test_the_pace_is_loaded_back_after_a_restart(world):
    world.app.pace.set(world.channel.id, 7)
    world.app.pace.paces = {}
    world.app.pace.load()
    assert world.app.pace.minutes(world.channel) == 7


async def test_a_slower_pace_holds_her_back_and_she_knows_she_is_late(world, monkeypatch):
    held = []

    async def hold(key, seconds):
        held.append(seconds)
        return seconds

    monkeypatch.setattr(world.app.pipeline, "_hold", hold)
    world.app.pace.set(world.channel.id, 5)
    world.replies.append("oh hey")
    await world.send(world.people["anna"], "mitski u there")
    assert held and 0.7 * 300 <= held[0] <= 1.3 * 300
    assert world.sent_text() == ["oh hey"]
    assert "You're only getting to this now" in world.prompts[-1]


async def test_no_pace_means_no_wait(world, monkeypatch):
    held = []

    async def hold(key, seconds):
        held.append(seconds)
        return seconds

    monkeypatch.setattr(world.app.pipeline, "_hold", hold)
    world.replies.append("hey")
    await world.send(world.people["anna"], "mitski hi")
    assert held == [] and world.sent_text() == ["hey"]


async def test_no_delay_servers_ignore_the_pace(world, monkeypatch):
    held = []

    async def hold(key, seconds):
        held.append(seconds)
        return seconds

    monkeypatch.setattr(world.app.pipeline, "_hold", hold)
    world.app.cfg.no_delay.add(world.guild.id)
    world.app.pace.set(world.guild.id, 30)
    world.replies.append("hey")
    await world.send(world.people["anna"], "mitski hi")
    assert held == []


async def test_a_quicker_pace_always_answers_quickly(world):
    world.app.pace.set(world.channel.id, -2)
    msg = FakeMessage(world.channel, world.people["anna"], "mitski what u doing")
    pace = world.app.pipeline._pace(Reply(world.channel, "direct", trigger=msg))
    assert pipeline.QUICK_PACE[0] <= pace <= pipeline.QUICK_PACE[1]


async def test_waiting_on_her_pace_doesnt_make_a_message_stale(world):
    msg = FakeMessage(world.channel, world.people["anna"], "so anyway")
    reply = Reply(world.channel, "direct", trigger=msg, waited=900, paced=900)
    assert not world.app.pipeline._too_old(reply, 950)
    assert world.app.pipeline._too_old(Reply(world.channel, "direct", trigger=msg, waited=900), 950)


def test_pace_words():
    assert words(0) == "her usual pace" and words(90) == "1.5h slower" and words(-5) == "up to 5 min quicker"
    assert short(0) == "0" and short(2.5) == "+2.5m" and short(-10) == "-10m"
