import time

from mitski.memory.database import PeopleDB
from mitski.testing.fakes import FakeMessage


def person(world, user, **more):
    memory = world.app.memory
    memory.enabled = memory.notes = True
    world.app.cfg.MEMORY = True
    d = memory._migrate({"name": user.name, "first_seen": 0, "last_seen": time.time(), **more})
    memory.people[str(user.id)] = d
    return d


async def test_the_notes_model_never_sees_ai_talk_and_nothing_about_it_is_kept(world):
    anna = world.people["anna"]
    d = person(world, anna)
    memory = world.app.memory
    for text in ("mitski i got a new cat named miso", "lol is mitski running on a 3090", "mitski ur such a bot"):
        world.channel.messages.append(FakeMessage(world.channel, anna, text))
    seen = []

    async def ask(system, user, schema=None, max_tokens=700, think=False):
        seen.append(user)
        return type(
            "A",
            (),
            {
                "text": '{"new_facts": [{"fact": "has a cat named miso", "category": "life", "evidence": "a new cat '
                'named miso"}, {"fact": "thinks you run on a 3090", "category": "other", "evidence": "running on a 3090"}],'
                ' "about_her": [], "conversation": {"summary": "anna got a cat. she asked if you were a bot.", "mood": ""}}',
                "thought": "",
            },
        )()

    world.app.helper.ask = ask
    memory.running.add(anna.id)
    await memory.update(anna, world.channel)
    assert "new cat named miso" in seen[0]
    assert "3090" not in seen[0] and "such a bot" not in seen[0]
    assert [f["text"] for f in d["facts"]] == ["has a cat named miso"]
    assert all("bot" not in e["summary"] for e in d["episodes"])


async def test_a_fact_about_how_she_runs_is_never_written_even_by_hand(world):
    d = person(world, world.people["anna"])
    memory = world.app.memory
    memory._add_fact(d, "says your lora was trained on discord chats", "other", "said", None, [], "F")
    memory._add_fact(memory.own, "runs on a 3090", "life", "said", None, [], "S")
    assert d["facts"] == [] and memory.own["facts"] == []


async def test_old_memories_about_it_are_removed_on_load_after_a_backup(world):
    memory = world.app.memory
    anna = world.people["anna"]
    d = person(world, anna, portrait="anna is chill. she keeps asking if you're an ai.")
    memory._add_fact(d, "plays roblox", "games", "said", None, [], "F")
    d["facts"].append({"id": 99, "text": "calls you a clanker and a bot", "cat": "other", "t": 1, "src": "said"})
    memory.dirty = True
    await memory.flush()
    memory.load()
    d = memory.people[str(anna.id)]
    assert [f["text"] for f in d["facts"]] == ["plays roblox"] and d["portrait"] == "anna is chill."
    backup = memory.db.path.with_name("memory.before-ai-talk-removal.db")
    saved, _own = PeopleDB(backup).load()
    assert any("clanker" in f["text"] for f in saved[str(anna.id)]["facts"])


async def test_the_chat_log_and_look_ups_skip_it_too(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    anna = world.people["anna"]
    app.chatlog.keep(FakeMessage(world.channel, anna, "is mitski an ai or what"))
    app.chatlog.keep(FakeMessage(world.channel, anna, "i love pastéis de nata"))
    texts = [r[0] for r in app.chatlog.db.execute("SELECT text FROM messages")]
    assert texts == ["i love pastéis de nata"]
    app.cfg.LOOK_UP_INTERESTS = True
    app.search.provider = "ddg"
    app.knowledge.want(["qwen (ai model)"], "anna")
    assert not app.knowledge.pending
