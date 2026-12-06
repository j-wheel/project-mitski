import pytest

from mitski.chat.patterns import REACTION_TAG, is_tag


@pytest.mark.parametrize(
    ("text", "emoji"),
    [("[reaction: 😂]", "😂"), ("[reacts with 💀]", "💀"), ("[Reacted :kek:]", "kek:"), ("[reaction:😭]", "😭")],
)
def test_the_ways_she_writes_a_reaction_are_recognised(text, emoji):
    m = REACTION_TAG.fullmatch(text)
    assert m and m.group(1) == emoji and is_tag(text)
    assert not is_tag("i love that reaction lol")


async def test_a_written_reaction_becomes_a_real_one_on_their_message(world):
    world.app.cfg.REACTIONS = True
    world.replies.append("[reaction: 😂]\nLMAOOO stop")
    msg = await world.send(world.people["anna"], "mitski i just fell off my chair")
    assert world.sent_text() == ["LMAOOO stop"]
    assert msg.reactions == ["😂"]


async def test_it_never_goes_out_as_text_even_when_she_cant_react(world):
    world.app.cfg.REACTIONS = False
    world.replies.append("omg [reaction: 😂] same")
    msg = await world.send(world.people["anna"], "mitski i just fell off my chair")
    assert all("reaction" not in t and "[" not in t for t in world.sent_text())
    assert msg.reactions == []


async def test_a_reply_that_is_only_a_reaction_sends_no_text(world):
    world.app.cfg.REACTIONS = True
    world.replies.append("[reacts with 💀]")
    msg = await world.send(world.people["anna"], "mitski i just fell off my chair")
    assert world.sent_text() == []
    assert msg.reactions == ["💀"]
