import time

from mitski.memory.database import PeopleDB


def person(**slots):
    return {"name": "bob", "first_seen": 0, "last_seen": time.time(), "talks": 9, "vibe": 0.0, "slots": slots}


def slot(value, src):
    return {"v": value, "src": src, "t": 1}


async def test_old_nicknames_are_dropped_on_load_after_a_backup(world):
    memory = world.app.memory
    memory.people["1"] = memory._migrate(
        person(nickname=slot("sappybear", "asked"), real_name=slot("rob", "said"), her_nick=slot("bean", "named"))
    )
    memory.dirty = True
    await memory.flush()
    backup = memory.db.path.with_name("memory.before-nickname-removal.db")

    memory.load()

    slots = memory.people["1"]["slots"]
    assert "nickname" not in slots and slots["real_name"]["v"] == "rob" and slots["her_nick"]["v"] == "bean"
    assert memory.dirty and backup.exists()
    saved, _own = PeopleDB(backup).load()
    assert saved["1"]["slots"]["nickname"]["v"] == "sappybear"
    await memory.flush()
    again, _own = PeopleDB(memory.db.path).load()
    assert "nickname" not in again["1"]["slots"]


async def test_call_me_is_no_longer_remembered(world):
    memory = world.app.memory
    memory.enabled = True
    world.app.cfg.MEMORY = True
    bob = world.people["bob"]
    memory.touch(bob, "you can call me sappybear")
    d = memory.get(bob.id)
    assert "nickname" not in d["slots"]
    data = {"profile": {"nickname": {"value": "sappybear", "evidence": "call me sappybear"}}}
    memory.apply_json(d, data, ["bob"], world.her.name, [("them", "call me sappybear")], took_part=True)
    assert "nickname" not in d["slots"]
    assert memory.call_name(d) is None
