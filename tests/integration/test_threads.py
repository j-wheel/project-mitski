def untangling(world, links):
    world.app.cfg.THREAD_LINKS = True
    asked = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        if "links" not in schema.get("properties", {}):
            return None
        asked.append(user)
        return {"links": links}

    world.app.helper.ask_json = ask_json
    return asked


async def busy_chat(world):
    for name, text in [
        ("anna", "what game are u guys playing"),
        ("bob", "wait did u see the new skin"),
        ("cara", "omg yes its so ugly"),
        ("bob", "SO ugly"),
        ("cara", "minecraft btw"),
    ]:
        await world.send(world.person(name), text, to_her=False)


def reply_prompt(world):
    return world.prompts[-1]


async def test_in_a_busy_chat_she_sees_which_message_a_line_answers(world):
    asked = untangling(world, [{"line": 5, "to": 1}, {"line": 3, "to": 2}, {"line": 4, "to": 3}])
    await busy_chat(world)
    world.replies.append("ya")
    await world.send(world.people["anna"], "mitski u playing too?")
    assert len(asked) == 1 and "[1] anna: what game are u guys playing" in asked[0]
    prompt = reply_prompt(world)
    assert 'cara (replying to anna: "what game are u guys playing"): minecraft btw' in prompt
    assert "cara (replying to bob" not in prompt and "bob (replying" not in prompt


async def test_each_line_is_only_worked_out_once(world):
    asked = untangling(world, [{"line": 5, "to": 1}])
    await busy_chat(world)
    world.replies += ["ya", "nah"]
    await world.send(world.people["anna"], "mitski u playing too?")
    await world.send(world.people["anna"], "mitski what about later?")
    assert len(asked) == 2
    assert "minecraft btw" not in asked[1].split("For each of these lines")[1]


async def test_two_looks_at_the_same_time_ask_only_once(world):
    import asyncio

    asked = untangling(world, [{"line": 5, "to": 1}])
    await busy_chat(world)
    msgs = list(world.channel.messages)
    await asyncio.gather(world.app.threads.link(msgs), world.app.threads.link(msgs))
    assert len(asked) == 1


async def test_the_answer_has_room_for_every_line(world):
    budgets = []

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        budgets.append((schema["properties"]["links"]["maxItems"], max_tokens))
        return {"links": []}

    world.app.cfg.THREAD_LINKS = True
    world.app.helper.ask_json = ask_json
    await busy_chat(world)
    await world.app.threads.link(list(world.channel.messages))
    [(lines, tokens)] = budgets
    assert tokens >= 30 * lines


async def test_a_quiet_chat_isnt_untangled(world):
    asked = untangling(world, [])
    await world.send(world.people["anna"], "what game are u playing", to_her=False)
    await world.send(world.people["bob"], "minecraft", to_her=False)
    world.replies.append("ya")
    await world.send(world.people["anna"], "mitski u too?")
    assert asked == []


async def test_made_up_links_are_ignored(world):
    untangling(world, [{"line": 5, "to": 5}, {"line": 4, "to": 2}, {"line": 2, "to": 9}])
    await busy_chat(world)
    world.replies.append("ya")
    await world.send(world.people["anna"], "mitski u playing too?")
    assert "(replying to" not in reply_prompt(world)


async def test_a_real_reply_from_a_few_lines_back_is_quoted_too(world):
    first = await world.send(world.people["anna"], "who wants pizza", to_her=False)
    for name, text in [("bob", "lol"), ("anna", "anyone??"), ("bob", "hm")]:
        await world.send(world.people[name], text, to_her=False)
    await world.send(world.people["bob"], "me", to_her=False, reference=first)
    world.replies.append("me too")
    await world.send(world.people["anna"], "mitski u?")
    assert 'bob (replying to anna: "who wants pizza"): me' in reply_prompt(world)
