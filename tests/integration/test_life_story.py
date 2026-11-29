from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def living(world, check=None):
    world.app.cfg.LIFE = True
    world.app.life.load()
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "contradicts" in (schema or {}).get("properties", {}):
            asked.append(user)
            return check
        return None

    world.app.helper.ask_json = ask_json
    return asked


async def test_her_life_story_is_made_on_first_run_and_its_core_is_in_her_prompt(world):
    living(world)
    assert world.app.life.path.exists() and len(world.app.life.entries) >= 35
    world.replies.append("heyy")
    await world.send(world.people["anna"], "mitski hi")
    assert "Your life: You were born on March 14, 2006" in world.prompts[-1]


async def test_a_question_about_her_brings_in_what_is_true_about_her(world):
    living(world)
    world.replies.append("my avós arroz de tomate omg")
    await world.send(world.people["anna"], "mitski whats ur fav food")
    prompt = world.prompts[-1]
    assert "True about you, and it fits here" in prompt and "arroz de tomate" in prompt
    assert "Mochi is your orange cat" not in prompt


async def test_small_talk_brings_in_none_of_it(world):
    living(world)
    world.replies.append("ahahaha")
    await world.send(world.people["anna"], "mitski gg that round was insane")
    assert "True about you, and it fits here" not in world.prompts[-1]


async def test_a_reply_that_goes_against_her_life_story_is_said_again(world):
    asked = living(world, {"contradicts": True, "what": "your cat is called Mochi"})
    world.replies += ["my dog rex is the best", "mochi is the best boy"]
    await world.send(world.people["anna"], "mitski do u have any pets")
    assert world.sent_text() == ["mochi is the best boy"]
    assert "my dog rex" in asked[0] and "That's not true about you: your cat is called Mochi" in world.prompts[-1]


async def test_a_reply_that_fits_is_not_touched(world):
    asked = living(world, {"contradicts": False, "what": ""})
    world.replies.append("i have a cat called mochi")
    await world.send(world.people["anna"], "mitski do u have any pets")
    assert world.sent_text() == ["i have a cat called mochi"] and len(asked) == 1


async def test_a_reply_she_tries_with_the_wrong_age_is_said_again(world):
    from types import SimpleNamespace as N

    from mitski.core.identity import Identity

    world.app.identity = Identity(N(HER_AGE=20, HER_GENDER="girl", HER_FROM="Portugal", HER_CITY="Lisbon"))
    world.replies += ["im 19 lol", "im 20 lol"]
    await world.send(world.people["anna"], "mitski how old r u")
    assert world.sent_text() == ["im 20 lol"]


async def test_the_life_command_shows_it_and_what_comes_up(world):
    living(world)
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, "!life"))
    await world.app.router.route(FakeMessage(channel, world.owner, "!life do u have pets"))
    await settle(world.app)
    out = "\n".join(m.content for m in channel.messages)
    assert "**life story**" in out and "cat Mochi" in out and "**cat Mochi** Mochi is your orange cat" in out


async def test_a_save_in_the_middle_of_a_lookup_doesnt_break_it(world):
    living(world)
    embed = world.app.memory.embed
    embed.url, embed.broken = "http://embed.test", None
    calls = []

    async def call(texts):
        calls.append(len(texts))
        embed.snapshot(keep=[])
        return [[1.0, 0.0] if "cat" in t.lower() or "pet" in t.lower() else [0.0, 1.0] for t in texts]

    embed._call = call
    assert await embed.docs(["a cat", "a dog"]) is not None
    picked = await world.app.life.relevant("do u have any pets?")
    assert "cat Mochi" in [e.about for e in picked]
    embed.snapshot(keep=[])
    before = len(calls)
    await world.app.life.relevant("whats ur fav food")
    assert calls[before:] == [1]
