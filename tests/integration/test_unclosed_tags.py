async def test_an_unfinished_tag_copied_from_the_chat_never_goes_out_as_text(world):
    world.replies.append(
        "lmaooo\n[sticker: Tsukasa Pat (A five-frame animation shows a large hand repeatedly patting the…"
    )
    await world.send(world.people["anna"], "mitski look at this")
    assert world.sent_text() == ["lmaooo"]


async def test_an_unfinished_picture_tag_is_still_a_picture_tag_not_text(world):
    world.replies.append("here\n[image: a cat in a bo")
    await world.send(world.people["anna"], "mitski show me a cat")
    assert not any("[" in t for t in world.sent_text())
