from types import SimpleNamespace

from mitski.testing.fakes import FakeChannel, FakeMessage, FakeUser, settle


def post(channel, author, text, embed=None):
    msg = FakeMessage(channel, author, text)
    if embed:
        msg.embeds = [SimpleNamespace(title=embed[0], description=embed[1], fields=[])]
    channel.messages.append(msg)
    return msg


def server(world):
    rules = FakeChannel(world.client, world.guild, "rules")
    news = FakeChannel(world.client, world.guild, "announcements")
    memes = FakeChannel(world.client, world.guild, "memes")
    spicy = FakeChannel(world.client, world.guild, "after-dark")
    spicy.nsfw = True
    bot = FakeUser("carl-bot", bot=True)
    anna, bob = world.people["anna"], world.people["bob"]
    post(rules, bot, "", embed=("Server rules", "1. be nice 2. no nsfw outside #after-dark"))
    post(rules, bot, "3. english only in #general")
    post(news, bot, "movie night every friday at 9pm!!")
    post(memes, anna, "lmaooo this cat")
    post(memes, bob, "the secret thing bob said")
    post(spicy, anna, "something spicy")
    return rules, news, memes, spicy


def answering(world, answer):
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "rules" not in (schema or {}).get("properties", {}):
            return None
        asked.append(user)
        return answer

    world.app.helper.ask_json = ask_json
    return asked


ANSWER = {
    "rules": ["be nice", "no nsfw outside #after-dark", "english only in #general"],
    "channels": [{"channel": "memes", "about": "memes and shitposts"}, {"channel": "#rules", "about": "server rules"}],
    "new_facts": ["movie night every friday"],
}


async def test_she_reads_the_rules_properly_and_only_glances_at_the_rest(world):
    rules, _news, memes, _spicy = server(world)
    world.app.cfg.ignored.add(world.people["bob"].id)
    asked = answering(world, ANSWER)
    await world.app.servers.study(world.guild)
    prompt = asked[0]
    assert "#rules, read properly" in prompt and "#memes, glanced at" in prompt
    assert "Server rules 1. be nice" in prompt and "movie night every friday" in prompt
    assert "lmaooo this cat" in prompt
    assert "something spicy" not in prompt and "secret thing" not in prompt
    entry = world.app.servers.entry(world.guild)
    assert entry["rules"] == ANSWER["rules"] and entry["studied"]
    assert entry["channels"][str(memes.id)] == {"name": "memes", "about": "memes and shitposts"}
    assert entry["channels"][str(rules.id)]["about"] == "server rules"
    assert [f["text"] for f in entry["facts"]] == ["movie night every friday"]


async def test_the_rules_and_the_channel_she_is_in_reach_her_prompt(world):
    _rules, _news, memes, _spicy = server(world)
    world.app.cfg.CHANNELS = [memes.id]
    world.app.cfg.channels.add(memes.id)
    answering(world, ANSWER)
    await world.app.servers.study(world.guild)
    blurb = world.app.servers.blurb(world.guild, memes)
    assert "Its rules: be nice; no nsfw outside #after-dark" in blurb
    assert "You're in #memes: memes and shitposts" in blurb
    assert "#memes" not in world.app.servers.blurb(world.guild, world.channel)


async def test_an_empty_answer_keeps_the_rules_she_knew(world):
    server(world)
    answering(world, ANSWER)
    await world.app.servers.study(world.guild)
    answering(world, {"rules": [], "channels": [], "new_facts": []})
    await world.app.servers.study(world.guild)
    assert world.app.servers.entry(world.guild)["rules"] == ANSWER["rules"]


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return "\n".join(m.content for m in channel.messages)


async def test_mem_with_a_server_id_shows_what_she_knows_and_update_looks_again(world):
    server(world)
    asked = answering(world, ANSWER)
    out = await command(world, f"!memory {world.guild.id}")
    assert "not looked around yet" in out and "rules** none" in out
    out = await command(world, f"!mem update {world.guild.id}")
    assert len(asked) == 1 and "looking around" in out
    out = await command(world, f"!mem {world.guild.id}")
    assert "`R1` be nice" in out and "#memes: memes and shitposts" in out and "`N1` movie night" in out
    out = await command(world, f"!forget {world.guild.id} R1")
    assert "- R1 be nice" in out
    assert world.app.servers.entry(world.guild)["rules"][0] == "no nsfw outside #after-dark"


async def test_she_looks_around_a_server_once_in_a_while_by_herself(world):
    server(world)
    asked = answering(world, ANSWER)
    world.app.cfg.SERVER_STUDY_DAYS = 7
    for i in range(3):
        world.app.servers.heard_in(FakeMessage(world.channel, world.people["anna"], f"hi {i}"))
    await settle(world.app)
    assert len(asked) == 1
    world.app.servers.heard_in(FakeMessage(world.channel, world.people["anna"], "again"))
    await settle(world.app)
    assert len(asked) == 1


async def test_pinned_messages_are_read_bots_and_embeds_too(world):
    server(world)
    general = world.channel
    bot = FakeUser("carl-bot", bot=True)
    pin = FakeMessage(general, bot, "")
    pin.embeds = [
        SimpleNamespace(
            title="Server guide",
            description="no spoilers in #general",
            fields=[],
            author=SimpleNamespace(name="staff"),
            footer=SimpleNamespace(text="updated by the mods"),
        )
    ]

    async def pins(limit=50):
        for m in [pin]:
            yield m

    general.pins = pins
    asked = answering(world, ANSWER)
    await world.app.servers.study(world.guild)
    prompt = asked[0]
    assert "(pinned) carl-bot: staff Server guide no spoilers in #general updated by the mods" in prompt
    assert "lmaooo this cat" in prompt
