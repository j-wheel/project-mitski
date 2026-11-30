from mitski.testing.fakes import FakeMessage


def chat(world):
    wheel, pipper, anna = world.owner, world.people["bob"], world.people["anna"]
    said = [
        (anna, "Me and mitskis period are synced"),
        (pipper, "i dont like ai zorry"),
        (anna, "I'll supply the robotics\nyou supply the AI\nbody and soul\nwe shall finally have sex"),
        (wheel, "the ghost must aquire a shell"),
        (pipper, "supply tis dih"),
        (wheel, "what i rly need is more vram & gpus"),
        (wheel, "24gb is the bane of my existence\nrtx pro 6000 has doubled in price since market introduction"),
    ]
    return [FakeMessage(world.channel, who, text) for who, text in said]


async def test_their_messages_stitched_together_are_an_echo(world):
    msgs = chat(world)
    drafts = world.app.drafts
    stitched = (
        "the ghost must aquire a shell / what i rly need is more vram & gpus / 24gb is the bane of my existence / "
        "rtx pro 6000 has doubled in price since market introduction /"
    )
    assert drafts.echoed([stitched], msgs) == [stitched]
    assert drafts.problem([stitched], msgs) == "echo"
    out_of_order = "what i rly need is more vram & gpus, the ghost must aquire a shell"
    assert drafts.echoed([out_of_order], msgs) == [out_of_order]


async def test_her_own_reply_that_quotes_a_bit_is_not_an_echo(world):
    msgs = chat(world)
    drafts = world.app.drafts
    mine = [
        "lmao 'we shall finally have sex' ur actually unhinged",
        "24gb is so not enough tho, prices are insane rn",
        "the ghost must aquire a shell is such a wheel thing to say",
    ]
    assert drafts.echoed(mine, msgs) == []
    assert drafts.problem(mine, msgs) is None
