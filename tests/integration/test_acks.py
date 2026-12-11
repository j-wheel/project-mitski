from dataclasses import replace

from mitski.core.texts import wording
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def favor(world, monkeypatch):
    real = world.app.pipeline._human_ask

    def asked(reply):
        reply.thought = replace(reply.thought, ask="favor")
        return real(reply)

    monkeypatch.setattr(world.app.pipeline, "_human_ask", asked)


def test_no_prompt_hands_her_a_stock_yes():
    for key in ("chat.doing_a_favor", "reminders.set", "reminders.already_set"):
        text = wording(key).lower()
        assert '"bet"' not in text and '"on it"' not in text and '"say less"' not in text, key


async def test_saying_yes_the_same_way_again_gets_redone(world, monkeypatch):
    favor(world, monkeypatch)
    world.app.acks.remember(["bet"])
    world.replies += ["bet", "ok gimme a sec"]
    await world.send(world.people["anna"], "mitski can u post the whole image")
    assert world.sent_text() == ["ok gimme a sec"]
    assert 'You keep saying "bet"' in world.prompts[-1]
    assert list(world.app.acks.said)[-1] == "ok gimme a sec"


async def test_she_is_told_how_she_said_yes_lately(world, monkeypatch):
    favor(world, monkeypatch)
    world.app.acks.remember(["say less"])
    world.app.acks.remember(["kk doing it"])
    world.replies.append("sure thing, sending it")
    await world.send(world.people["anna"], "mitski send me that song")
    assert '"kk doing it", "say less"' in world.prompts[0]
    assert world.sent_text() == ["sure thing, sending it"]


async def test_a_fresh_yes_goes_out_first_time(world, monkeypatch):
    favor(world, monkeypatch)
    world.replies.append("bet")
    await world.send(world.people["anna"], "mitski remind me later")
    assert world.sent_text() == ["bet"] and len(world.prompts) == 1


async def test_the_same_opener_over_and_over_counts_too(world):
    acks = world.app.acks
    acks.remember(["bet ill do it"])
    acks.remember(["bet sending now"])
    assert acks.stale(["bet gimme a min"]) == "bet gimme a min"
    assert acks.stale(["ya one sec"]) is None
    assert acks.stale(["this is a much longer line about the actual thing they asked me to do"]) is None


async def test_what_she_said_is_kept_across_restarts(world):
    world.app.acks.remember(["omw"])
    world.app.acks.said.clear()
    world.app.acks.load()
    assert list(world.app.acks.said) == ["omw"]


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return channel.messages[-1].content


async def test_forgetme_is_said_in_her_words_with_the_facts_underneath(world):
    world.replies.append("done, wiped u from my brain")
    out = await command(world, "!forgetme")
    assert out.startswith("done, wiped u from my brain\n-# forgot everything about you")
    assert "`!rememberme`" in out
    world.replies.append("ok ur back in my head")
    out = await command(world, "!rememberme")
    assert out == "ok ur back in my head\n-# remembering you again"


async def test_forgetme_falls_back_to_the_plain_line_when_her_model_is_down(world):
    async def down(*args, **kwargs):
        raise ConnectionError("no model")

    world.app.llm.generate = down
    out = await command(world, "!forgetme")
    assert out.startswith("done, i forgot what i knew about u")
