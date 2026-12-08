import discord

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


async def test_a_finished_board_is_read_instead_of_played(world):
    rows = [("crane", "absent absent present absent present"), ("sound", "correct correct correct correct correct")]
    tiles = []
    for word, states in rows:
        tiles += [{"s": s, "t": c.upper(), "k": "", "l": ""} for c, s in zip(word, states.split(), strict=True)]
    tiles += [{"s": "empty", "t": "", "k": "", "l": ""}] * 20

    class Frame:
        async def evaluate(self, js):
            return tiles if "querySelectorAll" in js else "Statistics"

    history, done = await world.app.wordle._already(Frame())
    assert done and history == [("crane", "--y-y"), ("sound", "ggggg")]
    tiles[5:] = [{"s": "empty", "t": "", "k": "", "l": ""}] * 25
    history, done = await world.app.wordle._already(Frame())
    assert not done and history == [("crane", "--y-y")]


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
