import time

import aiohttp
import yaml
from aiohttp import web

from mitski.social import twitter as tw
from mitski.social.routine import ASLEEP
from mitski.testing.fakes import FakeChannel, FakeMessage, settle

KEYS = {"X_API_KEY": "k", "X_API_SECRET": "s", "X_ACCESS_TOKEN": "t", "X_ACCESS_SECRET": "ts"}


def test_requests_are_signed_the_way_x_documents_it():
    header = tw.oauth_header(
        "POST",
        "https://api.twitter.com/1.1/statuses/update.json",
        (
            "xvz1evFS4wEEPTGEFPHBog",
            "kAcSOqF21Fu85e7zjz7ZN2U4ZRhfV3WpwPAoE3Z7kBw",
            "370773112-GmHxMAgYyLbNEtIKZeRNFsMKPR9EyMZeS9weJAEb",
            "LswwdoUaIvS8ltyTt5jkRh4J50vUPVVHtR2YPi5kE",
        ),
        params={"include_entities": "true", "status": "Hello Ladies + Gentlemen, a signed OAuth request!"},
        nonce="kYjzVBB8Y0ZFabxSWbWovY3uYSQ2pTgmZeNu2VS4cg",
        stamp=1318622958,
    )
    assert 'oauth_signature="hCtSmYh%2BiHYCEqBWrE7C7hYmtUk%3D"' in header


def test_a_tweet_loses_mentions_links_and_extra_hashtags():
    assert tw.tidy('"tweet: omg @anna look https://x.com/a #cats #mochi #lol"') == "omg look #cats"


def ready(world, **more):
    for k, v in {**KEYS, "TWITTER": True, **more}.items():
        setattr(world.app.cfg, k, v)
    world.app.twitter.load()
    return world.app.twitter


async def test_she_writes_one_that_passes_every_check(world):
    twitter = ready(world)
    world.app.cfg.BLACKLIST = ["doofus"]
    world.app.memory.people["1"] = {"name": "anna", "username": "anna_b"}
    world.replies += [
        "ur such a doofus",
        "anna is so annoying today",
        "is mitski an ai lol",
        "mochi just knocked my iced coffee over 😭",
    ]
    assert await twitter.write() == ""
    world.replies.append("mochi just knocked my iced coffee over 😭")
    assert await twitter.write() == "mochi just knocked my iced coffee over 😭"
    assert "Write one tweet of yours" in world.prompts[-1] and "anyone can read" in world.prompts[-1]


async def test_a_posted_tweet_is_kept_counted_and_not_repeated(world, monkeypatch):
    twitter = ready(world)
    sent = []

    async def send(text):
        sent.append(text)
        return "123"

    monkeypatch.setattr(twitter, "_send", send)
    world.replies.append("cant believe its monday already 😭")
    assert await twitter.post() == "123"
    assert sent == ["cant believe its monday already 😭"] and twitter.data["count"] == 1
    assert twitter.data["next_at"] > time.time()
    assert twitter.problem("cant believe its monday already 😭") == "repeats an old tweet"
    assert "tweets today" in twitter.report()


async def test_she_doesnt_tweet_without_keys_while_asleep_or_when_its_off(world, monkeypatch):
    twitter = ready(world, X_ACCESS_SECRET="")
    assert not twitter.on and "keys" in twitter.report()
    twitter = ready(world)
    twitter.data["next_at"] = 0
    assert twitter.due()
    monkeypatch.setattr(type(world.app.routine), "level", property(lambda self: ASLEEP))
    assert not twitter.due()
    world.app.cfg.TWITTER = False
    assert not twitter.on


async def test_it_talks_to_x_and_stops_when_the_keys_are_wrong(world, monkeypatch):
    seen = []

    async def create(request):
        seen.append((request.headers.get("Authorization", ""), await request.json()))
        if len(seen) == 1:
            return web.json_response({"data": {"id": "42", "text": "hi"}}, status=201)
        problem = "https://api.x.com/2/problems/oauth1-permissions"
        return web.json_response({"title": "Forbidden", "status": 403, "type": problem}, status=403)

    app = web.Application()
    app.router.add_post("/2/tweets", create)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    monkeypatch.setattr(tw, "API", f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/2/tweets")
    twitter = ready(world)
    world.app.http = aiohttp.ClientSession()
    try:
        assert await twitter.post("first tweet") == "42"
        assert (
            seen[0][0].startswith("OAuth ")
            and 'oauth_token="t"' in seen[0][0]
            and seen[0][1] == {"text": "first tweet"}
        )
        assert await twitter.post("second tweet") is None
        assert twitter.broken and not twitter.on
        assert "read and write" in twitter.report() and "regenerate" in twitter.report()
    finally:
        await world.app.http.close()
        world.app.http = None
        await runner.cleanup()


async def test_the_tweet_command(world, monkeypatch):
    twitter = ready(world, TWITTER=False)
    channel = FakeChannel(world.client, world.guild, "her-log")

    async def run(text):
        await world.app.router.route(FakeMessage(channel, world.owner, text))
        await settle(world.app)
        return channel.messages[-1].content

    assert await run("!tweet on") == "twitter on"
    assert yaml.safe_load(world.app.cfg.paths.config.read_text(encoding="utf-8"))["TWITTER"] is True
    world.replies.append("i need a nap so bad")
    assert await run("!tweet preview") == "**preview** i need a nap so bad"

    async def send(text):
        return "77"

    monkeypatch.setattr(twitter, "_send", send)
    world.replies.append("iced coffee szn forever")
    assert await run("!tw now") == "tweeted <https://x.com/i/status/77>"
    assert "1/" in await run("!tweet")
