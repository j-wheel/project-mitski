import time

from mitski.testing.fakes import FakeChannel, FakeMessage, settle


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


def known(world, user):
    memory = world.app.memory
    memory.enabled = True
    world.app.cfg.MEMORY = True
    d = memory._migrate({"name": user.name, "username": user.name, "first_seen": 0, "last_seen": time.time()})
    memory._add_fact(d, "plays cs2", "games", "said", None, [], "F")
    memory.people[str(user.id)] = d
    return d


async def test_a_frozen_memory_keeps_what_it_has_and_takes_nothing_new(world, monkeypatch):
    memory, anna = world.app.memory, world.people["anna"]
    d = known(world, anna)
    assert "froze her memory of anna" in await command(world, f"!freezem {anna.id}")
    updates = []
    monkeypatch.setattr(memory, "update", lambda user, channel: updates.append(user))
    memory.touch(anna, "im 25 years old, my name is annabelle")
    memory.overheard(anna, "i live in porto", world.channel)
    memory.her_said(anna, ["from now on ur toast"])
    memory.note_age(anna, 30, "bio says 30")
    memory.maybe_update(anna, world.channel, force=True)
    assert d["slots"] == {} and [f["text"] for f in d["facts"]] == ["plays cs2"] and updates == []
    assert d["since_notes"] == 0 and d["talks"] == 1
    assert "`frozen` since" in memory.describe(d)
    assert "anna" in await command(world, "!fzm")


async def test_unfreezing_lets_her_learn_again(world):
    memory, anna = world.app.memory, world.people["anna"]
    d = known(world, anna)
    await command(world, f"!freezem {anna.id}")
    assert "isn't frozen anymore" in await command(world, f"!ufm {anna.id}")
    memory.touch(anna, "im 25 years old")
    assert d["slots"]["age"]["v"] == 25


async def test_freezing_someone_she_doesnt_know_says_so(world):
    out = await command(world, f"!freezem {world.people['bob'].id}")
    assert "doesn't remember anything about" in out


async def test_a_frozen_memory_stays_frozen_after_a_restart(world):
    memory, anna = world.app.memory, world.people["anna"]
    known(world, anna)
    memory.freeze(anna.id)
    await memory.flush()
    memory.load()
    assert memory.frozen(anna)
