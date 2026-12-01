import json
import random
import time

from mitski.chat.practice import chats_from, human_score
from mitski.core.texts import wording

REAL = "NOOO WAY 😭"


def old_chats(world, n=2):
    path = world.app.cfg.paths.data_file("train.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "messages": [
                {"role": "system", "content": "you're mitski"},
                {"role": "user", "content": f"anna: guess who got the last ticket {i}"},
                {"role": "assistant", "content": REAL},
            ],
            "notes": "NOTES",
            "learn": [0],
        }
        for i in range(n)
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


def checklist(world, scores):
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "assistant" not in schema.get("properties", {}):
            return None
        reply = user.split("sent next:\n", 1)[1].split("\n\nAnswer", 1)[0]
        asked.append(reply)
        human = scores(reply)
        return {**dict.fromkeys(wording("practice.good"), human), **dict.fromkeys(wording("practice.bad"), not human)}

    world.app.helper.ask_json = ask_json
    return asked


def written(world):
    path = world.app.preferences.path
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


async def test_her_real_reply_beats_her_worst_practice_one(world):
    old_chats(world)
    world.replies += ["I think that sounds really fun!", "omg yes", "That is great news."]
    asked = checklist(world, lambda reply: reply in (REAL, "omg yes"))
    row = await world.app.practice.practise(rng=random.Random(0))
    assert row is not None and row["source"] == "practice" and row["kind"] == "practice"
    assert row["chosen"] == REAL and row["rejected"] in ("I think that sounds really fun!", "That is great news")
    assert row["turns"][-1][0] == "user" and row["notes"] == "NOTES"
    assert row["scores"] == {"chosen": 1.0, "rejected": 0.0}
    assert REAL in asked and len(asked) == 4
    assert written(world) == [row]


async def test_nothing_is_kept_when_her_practice_is_as_good_as_the_real_thing(world):
    old_chats(world)
    world.replies += ["omg no way", "NO WAY", "wait what"]
    checklist(world, lambda reply: True)
    assert await world.app.practice.practise(rng=random.Random(0)) is None
    assert written(world) == []


async def test_a_reply_that_copies_the_real_one_isnt_a_pair(world):
    old_chats(world, n=1)
    world.replies += [REAL, REAL, REAL]
    checklist(world, lambda reply: reply == REAL)
    assert await world.app.practice.practise() is None


async def test_she_practises_a_few_chats_a_day_and_not_the_same_one_twice(world):
    old_chats(world, n=2)
    world.app.cfg.PRACTICE_PER_DAY = 2
    checklist(world, lambda reply: reply == REAL)
    world.replies += ["I think so."] * 6
    first = await world.app.practice.practise(rng=random.Random(1))
    second = await world.app.practice.practise(rng=random.Random(1))
    assert first["turns"] != second["turns"]
    assert not world.app.practice.wants()
    assert "2 chats today" in world.app.practice.report()


async def test_practice_writes_at_background_priority(world):
    old_chats(world, n=1)
    seen = []
    script = world.app.llm.generate

    async def generate(prompt, *args, **kwargs):
        seen.append(kwargs)
        return await script(prompt, *args, **kwargs)

    world.app.llm.generate = generate
    checklist(world, lambda reply: reply == REAL)
    world.replies += ["I think so."] * 3
    await world.app.practice.practise()
    assert seen and all(k.get("background") and k.get("cache_key") == "practice" for k in seen)


async def test_downtime_practises_only_when_it_has_nothing_else_to_do(world):
    old_chats(world)
    checklist(world, lambda reply: reply == REAL)
    world.replies += ["I think so."] * 6
    downtime = world.app.downtime
    world.app.cfg.DOWNTIME = True
    world.app.gpu.last_busy = time.monotonic()
    await downtime.tick()
    assert written(world) == []
    world.app.gpu.last_busy = 0.0
    downtime.started = time.monotonic() - 3600
    await downtime.tick()
    assert len(written(world)) == 1


async def test_it_needs_the_preference_log_and_its_own_switch(world):
    old_chats(world)
    world.app.cfg.PREFERENCE_LOG = False
    assert not world.app.practice.wants()
    world.app.cfg.PREFERENCE_LOG = True
    world.app.cfg.PRACTICE = False
    assert not world.app.practice.wants()


def test_the_checklist_counts_good_things_said_and_bad_things_not_said():
    good, bad = wording("practice.good"), wording("practice.bad")
    assert human_score({**dict.fromkeys(good, True), **dict.fromkeys(bad, False)}) == 1.0
    assert human_score({**dict.fromkeys(good, False), **dict.fromkeys(bad, True)}) == 0.0
    assert human_score({"friend": True}) is None


def test_only_chats_that_end_with_her_reply_to_someone_are_used(tmp_path):
    path = tmp_path / "train.jsonl"
    rows = [
        {
            "messages": [
                {"role": "system", "content": "S"},
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "hey"},
            ]
        },
        {"messages": [{"role": "system", "content": "S"}, {"role": "assistant", "content": "alone"}]},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n", encoding="utf-8")
    [chat] = chats_from(path)
    assert chat["real"] == "hey" and chat["turns"] == [["user", "hi"]]


async def run_command(world, text):
    from mitski.testing.fakes import FakeChannel, FakeMessage, settle

    channel = getattr(world, "_log", None) or FakeChannel(world.client, world.guild, "her-log")
    world._log = channel
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return [m.content for m in channel.messages]


async def test_the_practice_command_pauses_chat_and_practises_in_the_foreground(world):
    old_chats(world, n=3)
    world.app.cfg.PRACTICE_PER_DAY = 2
    seen = []
    script = world.app.llm.generate

    async def generate(prompt, *args, **kwargs):
        seen.append((kwargs.get("background"), world.app.maintenance.paused))
        return await script(prompt, *args, **kwargs)

    world.app.llm.generate = generate
    checklist(world, lambda reply: reply == REAL)
    world.replies += ["I think so."] * 6
    said = await run_command(world, "!practice")
    assert said[-2].startswith("**practice** 2 chats, 3 tries each · chat paused")
    assert said[-1].startswith("**practice done** · 2 chats, 2 pairs kept")
    assert seen and all(background is False and paused for background, paused in seen)
    assert len(written(world)) == 2 and not world.app.maintenance.paused
    assert "last !practice: 2 chats, 2 pairs kept" in world.app.practice.report()
    said = await run_command(world, "!prac")
    assert said[-1].startswith("already practised on 2 chats today")
    world.replies += ["I think so."] * 3
    said = await run_command(world, "!pt 1")
    assert said[-1].startswith("**practice done** · 1 chats")


async def test_the_practice_command_says_why_it_cant(world):
    said = await run_command(world, "!practice")
    assert said[-1].startswith("no train.jsonl to practise on")
    old_chats(world)
    world.app.cfg.PREFERENCE_LOG = False
    said = await run_command(world, "!practice")
    assert said[-1] == "PREFERENCE_LOG is off, so nothing she learns would be kept"
    said = await run_command(world, "!practice stop")
    assert said[-1] == "not practising"
