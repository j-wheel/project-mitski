import time

import discord

from mitski.games import wordle
from mitski.testing.fakes import FakeMessage, settle


async def test_wordle_command_output_goes_to_the_log_not_the_chat(world, monkeypatch, caplog):
    played = []

    async def play(channel, forced=False, again=False):
        played.append(channel)
        return "3/6"

    monkeypatch.setattr(world.app.wordle, "play", play)
    caplog.set_level("INFO", logger="mitski")
    for text in ("!wordle", "!wordle status"):
        await world.app.router.route(FakeMessage(world.channel, world.owner, text))
        await settle(world.app)
    assert world.sent_text() == [] and played == [world.channel]
    assert "playing today's wordle in #general" in caplog.text
    assert "wordle in #general: 3/6" in caplog.text and "**wordle** off" in caplog.text


async def test_from_the_web_console_it_answers_there(world, monkeypatch):
    async def play(channel, forced=False, again=False):
        return "3/6"

    monkeypatch.setattr(world.app.wordle, "play", play)
    out = await world.app.dashboard.run(f"wordle {world.channel.id}")
    assert out == ["playing today's wordle in #general, this takes a minute or two"]
    assert await world.app.dashboard.run("wordle status")


async def test_she_doesnt_try_where_she_cant_use_activities(world, monkeypatch, caplog):
    played = []

    async def play(channel, forced=False, again=False):
        played.append(channel)
        return "3/6"

    monkeypatch.setattr(world.app.wordle, "play", play)
    perms = discord.Permissions(view_channel=True, send_messages=True, use_application_commands=True)
    world.guild.me = world.her
    world.channel.permissions_for = lambda member: perms
    caplog.set_level("INFO", logger="mitski")
    assert world.app.wordle.cant_play(world.channel) == "she can't use activities in #general"
    assert world.app.wordle.channels() == []
    out = await world.app.dashboard.run(f"wordle {world.channel.id}")
    assert out == ["she can't use activities in #general"] and played == []
    perms.use_embedded_activities = True
    assert world.app.wordle.cant_play(world.channel) is None


async def test_a_day_she_already_played_isnt_played_again_unless_forced(world, monkeypatch):
    played = []

    async def play(channel, forced=False, again=False):
        played.append(again)
        return "3/6"

    monkeypatch.setattr(world.app.wordle, "play", play)
    world.app.wordle.data["last"] = world.app.wordle.today
    out = await world.app.dashboard.run(f"wordle {world.channel.id}")
    assert out == ["she already played today's wordle, `wordle force` plays anyway"] and played == []
    await world.app.dashboard.run(f"wordle force {world.channel.id}")
    await settle(world.app)
    assert played == [True]


async def test_a_result_read_off_someone_elses_board_doesnt_cost_her_the_day(world):
    player = world.app.wordle
    result = {"day": player.today, "score": "X", "already": True, "guesses": []}
    player.file.save({"last": player.today, "results": [result]})
    player.load()
    assert not player.played_today()
    player.file.save({"last": player.today, "results": [{**result, "v": wordle.VERSION}]})
    player.load()
    assert player.played_today()


async def test_she_doesnt_leave_it_to_chance_after_a_failed_try_or_late_in_the_day(world, monkeypatch):
    player = world.app.wordle
    world.app.cfg.WORDLE = True
    world.app.cfg.WORDLE_HOURS = [0, 24]
    monkeypatch.setattr(wordle.random, "random", lambda: 0.99)
    monkeypatch.setattr(wordle, "HURRY_HOURS", 0)
    assert not player.due()
    player.data["tries"] = {player.today: 1}
    assert player.due()
    player.data["tries"] = {player.today: wordle.TRIES_PER_DAY}
    assert not player.due()
    player.data["tries"] = {}
    monkeypatch.setattr(wordle, "HURRY_HOURS", 24)
    assert player.due()


async def test_a_channel_discord_refused_is_left_alone_for_a_few_days(world, monkeypatch):
    player = world.app.wordle
    world.app.cfg.WORDLE_CHANNELS = [world.channel.id]
    world.guild.text_channels = [world.channel]
    monkeypatch.setattr(world.app.routine, "free_in", lambda guild_id: True)
    assert world.channel in player.channels()
    player.data["refused"] = {str(world.channel.id): time.time()}
    assert world.channel not in player.channels()
    player.data["refused"] = {str(world.channel.id): time.time() - wordle.REFUSED_FOR - 1}
    assert world.channel in player.channels()


async def test_activities_count_in_text_channels_even_though_discord_py_strips_them(world, monkeypatch):
    stripped = discord.Permissions(view_channel=True, send_messages=True, use_application_commands=True)
    world.guild.me = world.her
    world.channel.permissions_for = lambda member: stripped
    full = discord.Permissions(stripped.value)
    full.use_embedded_activities = True
    monkeypatch.setattr("mitski.games.wordle.unstripped", lambda channel, member: full)
    assert world.app.wordle.cant_play(world.channel) is None
    full.use_embedded_activities = False
    assert world.app.wordle.cant_play(world.channel) == "she can't use activities in #general"


async def test_an_admin_can_always_play(world):
    world.guild.me = world.her
    world.channel.permissions_for = lambda member: discord.Permissions(administrator=True)
    assert world.app.wordle.cant_play(world.channel) is None
