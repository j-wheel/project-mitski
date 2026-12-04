import re
import socket
import time
from datetime import UTC, datetime, timedelta

import aiohttp
import discord

import mitski.dashboard.auth as auth
from mitski.dashboard import maps, places
from mitski.testing.fakes import FakeMessage, FakeRelationship

POST = {"X-Mitski": "1"}


def fact(fid, text, cat, tags=()):
    return {"id": fid, "text": text, "cat": cat, "src": "said", "t": time.time(), "tags": list(tags)}


def slot(value):
    return {"v": value, "t": time.time(), "src": "said"}


def remember(world):
    memory = world.app.memory
    anna, bob, cara, dave = (world.person(n) for n in ("anna", "bob", "cara", "dave"))
    people = {
        anna: {
            "facts": [
                fact(1, "her best friend is bob", "people"),
                fact(2, "plays deadlock and valorant every night", "games", ["deadlock", "fps"]),
            ],
            "slots": {"location": slot("Lisbon, Portugal")},
        },
        bob: {
            "facts": [
                fact(1, "is really into valorant", "games", ["valorant", "fps", "shooter"]),
                fact(2, "lives in toronto now", "life"),
            ],
            "slots": {"hometown": slot("Brazil")},
        },
        cara: {
            "facts": [fact(1, "listens to laufey", "music", ["laufey", "jazz"]), fact(2, "is japanese", "life")],
        },
        dave: {"facts": [fact(1, "his ex-girlfriend is cara", "people")]},
    }
    for user, extra in people.items():
        memory.people[str(user.id)] = memory._migrate(
            {"name": user.name, "talks": 20, "first_seen": 0, "last_seen": time.time(), **extra}
        )
    return anna, bob, cara, dave


def test_the_kind_of_tie_comes_from_how_its_said():
    assert maps.relation_in("her ex-girlfriend is cara") == "ex"
    assert maps.relation_in("dating bob since june") == "partner"
    assert maps.relation_in("bob is her older brother") == "family"
    assert maps.relation_in("can't stand bob") == "beef"
    assert maps.relation_in("bob is her bestie") == "best friend"
    assert maps.relation_in("duos with bob in ranked") == "friend"
    assert maps.relation_in("bob came over yesterday") == "knows"


def test_places_are_read_from_how_people_put_it():
    assert places.country_of("Lisbon, Portugal") == "pt"
    assert places.country_of("new york") == "us"
    assert places.country_of("the U.S.") == "us"
    assert places.country_of("come with us") is None
    assert places.from_facts([{"text": "lives in toronto now"}, {"text": "is originally from brazil"}]) == ("ca", "br")
    assert places.from_facts([{"text": "is half korean"}]) == (None, "kr")
    assert places.flag("pt") == "🇵🇹"


def test_interests_come_from_tags_and_the_fact_itself():
    got = maps.interests_from(fact(1, "plays deadlock and valorant every night", "games", ["deadlock", "fps", "game"]))
    assert got == ["deadlock", "fps", "valorant"]
    assert maps.interests_from(fact(2, "her favourite band is the 1975", "music")) == ["1975"]


async def test_who_knows_who_with_friend_groups(world):
    anna, bob, cara, dave = remember(world)
    FakeRelationship(world.client, anna, discord.RelationshipType.friend)
    web = maps.social_web(world.app)
    kinds = {frozenset((e["a"], e["b"])): e["kind"] for e in web["edges"]}
    assert kinds[frozenset((str(anna.id), str(bob.id)))] == "best friend"
    assert kinds[frozenset((str(cara.id), str(dave.id)))] == "ex"
    nodes = {n["name"]: n for n in web["nodes"]}
    assert nodes["anna"]["her_friend"] and not nodes["bob"]["her_friend"]
    assert nodes["anna"]["group"] is not None and nodes["anna"]["group"] == nodes["bob"]["group"]
    assert nodes["cara"]["group"] is None


async def test_people_who_talk_together_get_linked(world):
    anna, _, cara, _ = remember(world)
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    start = datetime.now(UTC) - timedelta(hours=1)
    for i, who in enumerate([cara, anna, cara, anna, cara, anna]):
        msg = FakeMessage(world.channel, who, f"message number {i} about the patch")
        msg.created_at = start + timedelta(seconds=20 * i)
        app.chatlog.keep(msg)
    web = maps.social_web(app)
    talks = [e for e in web["edges"] if {e["a"], e["b"]} == {str(anna.id), str(cara.id)}]
    assert talks and talks[0]["kind"] == "talks" and talks[0]["talks"] >= 2


async def test_countries_from_profiles_and_facts(world):
    remember(world)
    world.app.cfg.HER_FROM = "Japan"
    got = maps.countries_map(world.app)
    people = {p["name"]: p for p in got["people"]}
    assert people["anna"]["country"] == "pt" and people["anna"]["origin"] is None
    assert people["bob"]["country"] == "ca" and people["bob"]["origin"] == "br"
    assert people["cara"]["country"] == "jp"
    assert people["dave"]["country"] is None and got["unknown"] == 1
    countries = {c["id"]: c for c in got["countries"]}
    assert countries["pt"]["people"] == 1 and countries["br"]["people"] == 0 and countries["jp"]["people"] == 1
    assert got["her"]["country"] == "jp" and countries["pt"]["name"] == "Portugal"


async def test_interests_and_who_is_alike(world):
    anna, bob, cara, _ = remember(world)
    got = maps.interests_map(world.app)
    shared = {i["name"]: i["people"] for i in got["interests"]}
    assert shared["valorant"] == 2 and shared["fps"] == 2 and shared["laufey"] == 1
    [pair] = got["similar"]
    assert {pair["a"], pair["b"]} == {str(anna.id), str(bob.id)} and set(pair["shared"]) == {"valorant", "fps"}
    assert {"p": str(cara.id), "i": "i:laufey"} in got["links"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def test_the_maps_are_served(world):
    remember(world)
    auth.ITERATIONS = 1000
    cfg = world.app.cfg
    cfg.DASHBOARD, cfg.DASHBOARD_PORT = True, free_port()
    await world.app.dashboard.start()
    world.app.dashboard.auth.set_pin("kitty-123")
    base = f"http://127.0.0.1:{cfg.DASHBOARD_PORT}"
    s = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))
    try:
        async with s.post(f"{base}/api/auth/login", json={"pin": "kitty-123"}, headers=POST) as r:
            assert r.status == 200
        for kind, key in (("social", "edges"), ("countries", "countries"), ("interests", "similar")):
            async with s.get(f"{base}/api/graph/{kind}") as r:
                assert r.status == 200 and key in await r.json(), kind
        async with s.get(f"{base}/api/graph/nope") as r:
            assert r.status == 404
        async with s.get(f"{base}/") as r:
            page = await r.text()
        assert re.search(r'src="/static/maps\.js\?v=\d+"', page) and re.search(
            r'href="/static/style\.css\?v=\d+"', page
        )
        assert r.headers["Cache-Control"] == "no-store"
        async with s.get(f"{base}/static/maps.js?v=1") as r:
            assert r.status == 200 and r.headers["Cache-Control"] == "no-cache"
    finally:
        await s.close()
        await world.app.dashboard.stop()
