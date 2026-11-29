from mitski.testing.fakes import FakeDM, FakeGuild, FakeMessage, FakeUser, settle


async def command(world, author, text, channel=None):
    before = len(world.client.sent)
    await world.app.router.route(FakeMessage(channel or world.channel, author, text))
    await settle(world.app)
    return "\n".join(m.content for m in world.client.sent[before:])


def amod(world, name="anna"):
    user = world.people[name]
    world.app.cfg.amod.add(user.id)
    return user


def known(world, user, fact):
    memory = world.app.memory
    memory.enabled = True
    d = memory._migrate({"name": user.name, "first_seen": 0, "last_seen": 0})
    memory.people[str(user.id)] = d
    memory._add_fact(d, fact, "likes", "said", None, [], "F")
    return d


async def test_an_amod_sees_their_own_memory_and_anyone_in_the_server(world):
    anna, bob = amod(world), world.people["bob"]
    known(world, anna, "loves tea")
    known(world, bob, "hates tea")
    for text in ("!mem", "!memory", f"!mem {anna.id}", f"!mem <@{anna.id}>", "!m anna", "!mem me"):
        out = await command(world, anna, text)
        assert "loves tea" in out and "hates tea" not in out, text
    for text in (f"!mem {bob.id}", f"!mem <@{bob.id}>", "!mem bob"):
        out = await command(world, anna, text)
        assert "hates tea" in out and "loves tea" not in out, text
    assert await command(world, anna, "!mem anna update") == "look-up only"
    assert await command(world, anna, "!mem nobodyhere") == "no one called `nobodyhere`"


async def test_someone_from_another_server_or_a_server_is_off_limits(world):
    anna = amod(world)
    stranger = FakeUser("zed")
    elsewhere = FakeGuild("other place")
    elsewhere.members.append(stranger)
    world.client.guilds.append(elsewhere)
    known(world, stranger, "lives far away")
    for text in (f"!mem {stranger.id}", "!mem zed", "!feel zed", f"!mem {world.guild.id}"):
        out = await command(world, anna, text)
        assert out in ("not in this server", f"no one called `{world.guild.id}`") and "far away" not in out, text
    assert await command(world, anna, f"!mem {world.her.id}") == "not her"


async def test_in_dms_an_amod_only_sees_themselves(world):
    anna, bob = amod(world), world.people["bob"]
    known(world, anna, "loves tea")
    known(world, bob, "hates tea")
    dm = FakeDM(world.client, anna)
    assert "loves tea" in await command(world, anna, "!mem", channel=dm)
    assert await command(world, anna, "!mem bob", channel=dm) == "only yourself in dms"


async def test_an_amod_cant_edit_anything(world):
    anna = amod(world)
    d = known(world, anna, "loves tea")
    for text in ("!forget anna all", "!note anna likes cake", "!set anna age 30", "!feel anna reset", "!ac 123"):
        await command(world, anna, text)
    assert [f["text"] for f in d["facts"]] == ["loves tea"] and "age" not in d["slots"]
    assert world.app.cfg.channels == {world.channel.id} or world.channel.id in world.app.cfg.channels
    assert await command(world, anna, "!feel anna like 100") == "look-up only"


async def test_feel_and_mood_only_show_their_side(world):
    anna, bob = amod(world), world.people["bob"]
    known(world, anna, "loves tea")
    known(world, bob, "hates tea")
    feelings = world.app.feelings
    world.app.cfg.MOOD = True
    feelings.mood.felt["irritated"] = {"v": 0.6, "t": __import__("time").time(), "why": "bob called you annoying"}
    out = await command(world, anna, "!feel")
    assert out.startswith("**anna**")
    assert (await command(world, anna, "!feel bob")).startswith("**bob**")
    mood = await command(world, anna, "!mood")
    assert "irritated" in mood and "bob" not in mood
    assert "bob called you annoying" in await command(world, world.owner, "!mood")


async def test_amod_help_lists_only_what_they_can_use(world):
    anna = amod(world)
    out = await command(world, anna, "!help")
    assert out.startswith("**commands**") and "`mem`" in out and "`feel`" in out and "`models`" in out
    assert "`forget`" not in out and "`addchannel`" not in out and "`maintenance`" not in out
    assert "what she remembers about you" in await command(world, anna, "!help mem")
    assert "no command called `forget`" in await command(world, anna, "!help forget")
    assert "`forget`" in await command(world, world.owner, "!help")


async def test_stats_for_amods_and_nothing_for_everyone_else(world):
    anna, bob = amod(world), world.people["bob"]
    out = await command(world, anna, "!st")
    assert "background tasks running" in out and "downtime" not in out
    assert await command(world, bob, "!st") == ""
    assert await command(world, bob, "!mem") == ""
    assert await command(world, bob, "!help") == ""
