import socket
import time
from datetime import UTC, datetime, timedelta

import aiohttp

import mitski.dashboard.auth as auth
from mitski.dashboard import views
from mitski.testing.fakes import FakeMessage

POST = {"X-Mitski": "1"}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def serve(world):
    auth.ITERATIONS = 1000
    cfg = world.app.cfg
    cfg.DASHBOARD = True
    cfg.DASHBOARD_PORT = free_port()
    await world.app.dashboard.start()
    world.app.dashboard.auth.set_pin("kitty-123")
    s = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))
    base = f"http://127.0.0.1:{cfg.DASHBOARD_PORT}"
    async with s.post(f"{base}/api/auth/login", json={"pin": "kitty-123"}, headers=POST) as r:
        assert r.status == 200
    return base, s


def remember(world):
    memory = world.app.memory
    anna, bob = world.people["anna"], world.people["bob"]
    now = time.time()
    memory.people[str(anna.id)] = memory._migrate(
        {
            "name": "anna",
            "talks": 40,
            "first_seen": now - 86400 * 9,
            "last_seen": now,
            "facts": [
                {"id": 1, "text": "her best friend is bob", "cat": "people", "src": "said", "t": now},
                {
                    "id": 2,
                    "text": "plays deadlock",
                    "cat": "games",
                    "src": "said",
                    "t": now,
                    "was": [{"text": "plays valorant", "until": now}],
                },
            ],
            "episodes": [{"id": 1, "t": now - 3600, "summary": "talked about her exams", "where": "#general"}],
            "portrait": "a chaotic gamer",
        }
    )
    memory.people[str(bob.id)] = memory._migrate({"name": "bob", "talks": 12, "first_seen": now, "last_seen": now})
    return anna, bob


def chat(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    anna, bob = world.people["anna"], world.people["bob"]
    start = datetime.now(UTC) - timedelta(hours=1)
    stranger = world.person("cara")
    lines = [
        (stranger, "hi guys"),
        (anna, "omg the new deadlock patch is crazy"),
        (bob, "omg yes the patch is so good"),
        (world.her, "omg i love the patch"),
        (anna, "omg the patch broke my aim"),
        (world.her, "omg same lmao"),
    ]
    for i, (who, text) in enumerate(lines):
        msg = FakeMessage(world.channel, who, text)
        msg.created_at = start + timedelta(seconds=20 * i)
        app.chatlog.keep(msg)


async def test_the_memory_browser_gets_everything_about_someone(world):
    anna, _ = remember(world)
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/memory/{anna.id}") as r:
            p = await r.json()
        assert p["name"] == "anna" and p["portrait"] == "a chaotic gamer"
        assert [f["id"] for f in p["facts"]] and p["facts"][1]["was"][0]["text"] == "plays valorant"
        assert p["episodes"][0]["summary"] == "talked about her exams"
        async with s.get(f"{base}/api/memory/999") as r:
            assert r.status == 404
        async with s.get(f"{base}/api/memory/abc") as r:
            assert r.status == 400
        async with s.get(f"{base}/api/memory/her") as r:
            assert "facts" in await r.json()
        async with s.post(f"{base}/api/command", json={"text": f"forget {anna.id} F1"}, headers=POST) as r:
            assert "her best friend is bob" in (await r.json())["out"][0]
        async with s.get(f"{base}/api/memory/{anna.id}") as r:
            assert [f["id"] for f in (await r.json())["facts"]] == [2]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_web_of_people_links_her_mentions_and_who_talks_together(world):
    anna, bob = remember(world)
    chat(world)
    g = views.graph(world.app)
    ids = {n["id"] for n in g["nodes"]}
    assert {"her", str(anna.id), str(bob.id)} <= ids
    kinds = {(e["kind"], e["a"], e["b"]) for e in g["edges"]}
    assert all(e["a"] in ids and e["b"] in ids for e in g["edges"])
    assert ("her", "her", str(anna.id)) in kinds
    assert ("mentions", str(anna.id), str(bob.id)) in kinds
    assert any(k == "talks" and {a, b} == {str(anna.id), str(bob.id)} for k, a, b in kinds)


async def test_words_a_word_tree_and_chat_search(world):
    remember(world)
    chat(world)
    app = world.app
    hers = views.word_cloud(app, "her")
    assert hers["messages"] == 2 and hers["words"][0]["w"] == "omg"
    everyone = {w["w"]: w["n"] for w in views.word_cloud(app, "all")["words"]}
    assert everyone["patch"] == 3 and "the" not in everyone
    tree = views.word_tree(app, "omg", "all")
    assert tree["n"] == 3 and tree["kids"][0]["w"] == "the" and tree["kids"][0]["n"] == 2
    before = views.word_tree(app, "patch", "all", after=False)
    assert before["kids"][0]["w"] == "the"
    found = views.search_chats(app, "aim")
    assert [m["text"] for m in found] == ["omg the patch broke my aim"]
    assert {m["text"] for m in views.search_chats(app, "", "her")} == {"omg i love the patch", "omg same lmao"}
    assert views.search_chats(app, "100%") == []
    grid = views.heatmap(app)
    assert grid["total"] == 4 and sum(map(sum, grid["grid"])) == 4
    assert sum(d["hers"] for d in views.counts_by_day(app)) == 2


async def test_the_other_pages_have_their_data(world):
    remember(world)
    base, s = await serve(world)
    try:
        for path in (
            "graph",
            "words?who=her",
            "wordtree?root=omg",
            "chats?q=x",
            "heatmap",
            "daily",
            "her",
            "channels",
            "people/options",
        ):
            async with s.get(f"{base}/api/{path}") as r:
                assert r.status == 200, path
        async with s.get(f"{base}/api/her") as r:
            her = await r.json()
        assert {"spells", "mood", "mood_history", "body", "drift"} <= set(her)
        async with s.get(f"{base}/api/channels") as r:
            servers = (await r.json())["servers"]
        assert servers[0]["name"] == "the server"
        async with s.get(f"{base}/static/pages.js") as r:
            assert r.status == 200
    finally:
        await s.close()
        await world.app.dashboard.stop()
