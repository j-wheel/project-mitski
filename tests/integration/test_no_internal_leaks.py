async def test_a_draft_that_types_out_her_search_is_rewritten(world):
    world.replies.extend(["search for: hideyoshi umineko", "omg wait lemme find it"])
    await world.send(world.people["anna"], "mitski can u look for the photo and post it pls")
    assert world.sent_text() == ["omg wait lemme find it"]
    assert "talking to your own tools or notes" in world.prompts[-1]


async def test_her_notes_never_go_out_even_if_every_draft_has_them(world):
    world.replies.extend(["wants: to find fanart\nhaha ok"] * 6)
    await world.send(world.people["anna"], "mitski find me fanart")
    assert all("wants:" not in t for t in world.sent_text())


async def test_a_tool_call_hidden_in_a_line_is_cut_out(world):
    world.replies.append("ok gimme a sec [search: hideyoshi umineko]")
    await world.send(world.people["anna"], "mitski can u find hideyoshi")
    assert world.sent_text() == ["ok gimme a sec"]
