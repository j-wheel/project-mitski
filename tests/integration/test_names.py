import time

import pytest

from mitski.social.nicknames import asked_for, clean_nick
from mitski.testing.fakes import FakeChannel, FakeMessage, FakeUser, settle


def person(world, user, **extra):
    memory = world.app.memory
    d = memory._migrate({"name": user.name, "username": user.name, "first_seen": 0, "last_seen": time.time(), **extra})
    memory.people[str(user.id)] = d
    return d


def slot(value, src="her"):
    return {"v": value, "src": src, "t": 1}


async def test_a_nickname_she_never_gave_them_isnt_saved(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    person(world, world.people["bob"])
    lines = [("her", "bob ur so dumb"), ("her", "bob stop"), ("them", "lol")]
    data = {"her_nickname_for_them": "bob"}
    memory.apply_json(d, data, ["anna"], "mitski", lines, uid=anna.id, hers_to="")
    assert memory.call_name(d) is None


async def test_a_name_she_uses_for_them_twice_still_counts(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    data = {"her_nickname_for_them": "toast"}
    memory.apply_json(d, data, ["anna"], "mitski", [("her", "hi toast")], uid=anna.id, hers_to="hi toast\ntoast stop")
    assert memory.call_name(d) == "toast"


async def test_someone_elses_name_is_never_her_nickname_for_them(world):
    memory, anna, bob = world.app.memory, world.people["anna"], world.people["bob"]
    d = person(world, anna)
    person(world, bob)
    changes = memory.apply_json(
        d, {"her_nickname_for_them": "bob"}, ["anna"], "mitski", [], uid=anna.id, hers_to="from now on ur bob"
    )
    assert memory.call_name(d) is None
    assert any("not calling them bob: that's bob's name" in c for c in changes)


async def test_her_own_name_is_never_their_nickname(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    her = world.her.name
    memory.apply_json(d, {"her_nickname_for_them": her}, ["anna"], her, [], uid=anna.id, hers_to=f"ur {her} now")
    assert memory.call_name(d) is None
    memory.her_said(anna, [f"from now on ur {her}"])
    assert memory.call_name(d) is None


async def test_what_they_call_her_must_be_said_to_her_and_not_be_someone_elses_name(world):
    memory, anna, bob = world.app.memory, world.people["anna"], world.people["bob"]
    d = person(world, anna)
    person(world, bob)
    lines = [("them", "bob come here")]
    memory.apply_json(d, {"their_name_for_her": "bob"}, ["anna"], "mitski", lines, uid=anna.id, theirs_to_her="")
    assert "calls_her" not in d
    memory.apply_json(
        d, {"their_name_for_her": "bob"}, ["anna"], "mitski", lines, uid=anna.id, theirs_to_her="bob come here"
    )
    assert "calls_her" not in d
    memory.apply_json(
        d,
        {"their_name_for_her": "doll"},
        ["anna"],
        "mitski",
        [("them", "hi doll")],
        uid=anna.id,
        theirs_to_her="hi doll",
    )
    assert d["calls_her"]["v"] == "doll"


async def test_she_doesnt_take_someone_elses_name_as_her_own(world):
    anna, bob = world.people["anna"], world.people["bob"]
    person(world, anna, calls_her={"v": "bob", "t": 1})
    person(world, bob)
    names = world.app.addressing.her_names()
    assert "bob" not in names and world.her.name.lower() in names


async def test_they_say_its_not_their_name_and_the_nickname_goes(world):
    memory, anna = world.app.memory, world.people["anna"]
    memory.enabled = True
    world.app.cfg.MEMORY = True
    d = person(world, anna, slots={"her_nick": slot("sam")})
    memory.touch(anna, "thats not my name lol")
    assert memory.call_name(d) is None
    d["slots"]["her_nick"] = slot("sam")
    memory.touch(anna, "who is sam")
    assert memory.call_name(d) is None


async def test_wrong_names_already_in_her_memory_are_cleaned_up(world):
    memory, anna, bob = world.app.memory, world.people["anna"], world.people["bob"]
    d = person(world, anna, slots={"her_nick": slot("bob")}, calls_her={"v": "bob", "t": 1})
    person(world, bob)
    fixed = memory.check_names()
    assert memory.call_name(d) is None and "calls_her" not in d and len(fixed) == 2


async def test_someone_elses_i_statement_isnt_a_fact_about_them(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = person(world, anna)
    lines = [("other", "i live in lisbon"), ("other", "anna lives in porto")]
    data = {
        "new_facts": [
            {"fact": "lives in lisbon", "category": "life", "evidence": "i live in lisbon"},
            {"fact": "lives in porto", "category": "life", "evidence": "anna lives in porto"},
        ]
    }
    memory.apply_json(d, data, ["anna"], "mitski", lines, uid=anna.id)
    assert [f["text"] for f in d["facts"]] == ["lives in porto"]


@pytest.mark.parametrize(
    ("text", "nick"),
    [
        ("mitski change ur nickname to bean pls", "bean"),
        ("can u set your nick here to: kitty queen", "kitty queen"),
        ("rename yourself to goblin lol", "goblin"),
        ("change ur name to @everyone", ""),
        ("what's ur name", ""),
    ],
)
def test_reading_a_nickname_ask(text, nick):
    assert asked_for(text) == nick


def test_cleaning_a_nickname():
    assert clean_nick('"bean"') == "bean" and clean_nick("x" * 40) == "" and clean_nick("see discord.gg/x") == ""


def me_in(world, nick=None):
    me = FakeUser(world.her.name, uid=world.her.id)
    me.nick = nick
    edits = []

    async def edit(**kwargs):
        edits.append(kwargs)
        me.nick = kwargs.get("nick")

    me.edit = edit
    world.guild.me = me
    return edits


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


async def test_she_changes_her_server_nickname_when_asked_and_knows_it(world):
    edits = me_in(world)
    world.app.cfg.SERVER_NICK_ASK_CHANCE = 1.0
    world.replies += ["ok fine im bean now", "hey"]
    await world.send(world.people["anna"], "mitski change ur nickname to bean")
    assert edits == [{"nick": "bean"}] and world.guild.me.nick == "bean"
    assert 'change your nickname here to "bean", and you\'re doing it' in world.prompts[0]
    await world.send(world.people["anna"], "bean hi")
    assert 'Your nickname on this server is "bean"' in world.prompts[-1]
    assert "bean" in world.app.addressing.her_names() and "bean" in world.app.messages.own_names()


async def test_she_can_say_no_and_never_takes_someone_elses_name(world):
    edits = me_in(world)
    world.app.cfg.SERVER_NICK_ASK_CHANCE = 0.0
    world.replies += ["nah", "lol no"]
    await world.send(world.people["anna"], "mitski change ur nickname to bean")
    assert "you don't feel like it" in world.prompts[0]
    world.app.cfg.SERVER_NICK_ASK_CHANCE = 1.0
    await world.send(world.people["anna"], "mitski change ur nickname to bob")
    assert "you're not taking that one" in world.prompts[-1] and edits == []


async def test_nick_command_sets_clears_and_lets_her_pick(world):
    edits = me_in(world)
    gid = world.guild.id
    assert "is now **kitty**" in await command(world, f"!nick {gid} kitty")
    world.replies.append("gremlin")
    assert "is now **gremlin**" in await command(world, f"!nk {gid} auto")
    assert "is now **no nickname**" in await command(world, f"!nick {gid} off")
    assert [e["nick"] for e in edits] == ["kitty", "gremlin", None]
    world.replies.append("KEEP")
    assert "keeps no nickname" in await command(world, f"!nick {gid} auto")
    assert "no nickname" in await command(world, "!nicks")


async def test_a_nickname_follows_the_servers_rules(world):
    me_in(world)
    gid = world.guild.id
    assert "safe-mode" in await command(world, f"!nick {gid} fuck off")
    world.app.policy.set_mode(gid, "unrestricted")
    assert "too explicit" in await command(world, f"!nick {gid} send nudes")
    world.app.cfg.ADULT_CONTENT = "all_channels"
    assert "is now **send nudes**" in await command(world, f"!nick {gid} send nudes")


async def test_she_thinks_up_a_new_one_now_and_then(world, monkeypatch):
    edits = me_in(world)
    nicks = world.app.nicknames
    nicks.data[str(world.guild.id)] = {"next_at": time.time() - 1}
    world.replies.append("menace")
    await nicks.tick()
    await settle(world.app)
    assert edits == [{"nick": "menace"}] and nicks.data[str(world.guild.id)]["next_at"] > time.time()
