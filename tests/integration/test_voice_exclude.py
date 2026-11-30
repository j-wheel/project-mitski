from types import SimpleNamespace as NS

import yaml

import mitski.voice.service as service
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def voice_on(world, monkeypatch):
    voice = world.app.voice
    joined = []
    room = NS(name="general vc", guild=world.guild, id=4242)
    monkeypatch.setattr(type(voice), "active", property(lambda self: True))
    monkeypatch.setattr(voice, "can_join", lambda force=False: True)
    monkeypatch.setattr(voice.rooms, "pick", lambda msg, me: (room, ""))
    monkeypatch.setattr(voice, "people", lambda channel: [1, 2, 3])
    monkeypatch.setattr(voice, "where", lambda guild: None)
    monkeypatch.setattr(service, "joinable", lambda channel: True)
    monkeypatch.setattr(service, "per_tick", lambda p, tick: 1.0)

    async def join(channel, why, delay=0.0, solo=False):
        joined.append(why)

    monkeypatch.setattr(voice, "join", join)
    world.app.tasks.spawn = lambda coro, name="": (joined.append(name), coro.close())
    world.app.cfg.VOICE_TALK_CHANCE = 1.0
    world.app.cfg.VOICE_ASKED_CHANCE = 1.0
    world.app.cfg.VOICE_JOIN_CHANCE = 1.0
    world.guild.voice_channels = [room]
    monkeypatch.setattr(world.app, "her_guilds", lambda: [world.guild])
    return voice, joined


async def test_an_excluded_server_only_gets_her_in_vc_when_asked(world, monkeypatch):
    voice, joined = voice_on(world, monkeypatch)
    world.app.cfg.voice_exclude.add(world.guild.id)
    anna = world.people["anna"]
    assert voice.heard(FakeMessage(world.channel, anna, "who's in vc rn"), to_her=False) is None
    await voice._maybe_join()
    assert joined == []
    assert voice.heard(FakeMessage(world.channel, anna, "mitski join vc"), to_her=True) == "join"
    assert joined == ["voice-join"]


async def test_other_servers_work_like_before(world, monkeypatch):
    voice, joined = voice_on(world, monkeypatch)
    assert voice.heard(FakeMessage(world.channel, world.people["anna"], "who's in vc rn"), to_her=False) == "join"
    await voice._maybe_join()
    assert joined == ["voice-join", "3 people were in there"]


async def test_the_novoice_commands_change_it_live_and_in_the_config(world):
    channel = FakeChannel(world.client, world.guild, "her-log")

    async def run(text):
        await world.app.router.route(FakeMessage(channel, world.owner, text))
        await settle(world.app)
        return channel.messages[-1].content

    gid = world.guild.id
    assert "won't hop into vc by herself in the server" in await run(f"!novoice {gid}")
    assert gid in world.app.cfg.voice_exclude
    saved = yaml.safe_load(world.app.cfg.paths.config.read_text(encoding="utf-8"))
    assert saved["VOICE_EXCLUDE"] == [gid]
    assert "the server" in await run("!lnv")
    assert await run(f"!yv {gid}") == f"- can hop into vc by herself in the server `{gid}` again"
    assert gid not in world.app.cfg.voice_exclude
    assert "none, she can hop in anywhere" in await run("!listnovoice")
