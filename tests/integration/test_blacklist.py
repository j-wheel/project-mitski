import re

import yaml

from mitski.chat.blacklist import entries_in, pattern
from mitski.testing.fakes import FakeChannel, FakeMessage, settle


def matches(entry, text):
    return bool(re.search(pattern(entry), text, re.I))


def test_a_word_is_found_however_she_spells_it_but_not_inside_other_words():
    for text in ("ur such a doofus", "DOOFUS", "dooofusss lol", "d00fus", "doofuses", "big doofus!"):
        assert matches("doofus", text), text
    for text in ("doofusy", "undoofus", "dofus", "doof us"):
        assert not matches("doofus", text), text
    assert matches("big dummy", "ur a big   dummy") and matches("big dummy", "big-dummy")
    assert not matches("big dummy", "bigdummy")
    assert matches("doof*", "so doofy") and matches("*fus", "megafus")
    assert entries_in('doofus, Big Dummy, "a, b"') == ["a, b", "doofus", "big dummy"]


async def command(world, text):
    channel = FakeChannel(world.client, world.guild, "her-log")
    await world.app.router.route(FakeMessage(channel, world.owner, text))
    await settle(world.app)
    return "\n".join(m.content for m in channel.messages)


def saved(world):
    return yaml.safe_load(world.app.cfg.paths.config.read_text(encoding="utf-8")).get("BLACKLIST")


async def test_words_are_added_listed_and_removed_live_and_saved(world):
    out = await command(world, "!blacklist add doofus, big dummy")
    assert "+ `doofus`" in out and "+ `big dummy`" in out
    assert saved(world) == ["doofus", "big dummy"] and world.app.blacklist.entries == ["doofus", "big dummy"]
    assert "already on it" in await command(world, "!bw doofus")
    listed = await command(world, "!blacklist")
    assert "**blacklist** (2)" in listed and "`big dummy`" in listed
    out = await command(world, "!blacklist remove big dummy, nope")
    assert "- `big dummy`" in out and "`nope` not on it" in out and saved(world) == ["doofus"]
    assert "cleared 1" in await command(world, "!blacklist clear")
    assert saved(world) == []


async def test_a_reply_with_a_blacklisted_word_is_written_again_without_it(world):
    world.app.cfg.BLACKLIST = ["doofus"]
    world.replies += ["ur such a doofus lol", "ur so silly lol"]
    await world.send(world.people["anna"], "mitski i tripped again")
    assert world.sent_text() == ["ur so silly lol"]
    assert 'Never say "doofus"' in world.prompts[-1]
    assert "doofus" not in world.prompts[0].lower()


async def test_she_stays_quiet_rather_than_say_it(world):
    world.app.cfg.BLACKLIST = ["doofus"]
    world.replies += ["DOOFUS", "d00fus haha"]
    await world.send(world.people["anna"], "say doofus")
    assert not any("doofus" in t.lower() or "d00fus" in t.lower() for t in world.sent_text())


async def test_the_sender_holds_back_any_line_that_still_has_one(world):
    world.app.cfg.BLACKLIST = ["doofus"]
    await world.app.sender.send(world.channel, ["hi doofus", "how r u"])
    assert world.sent_text() == ["how r u"]
