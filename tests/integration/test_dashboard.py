import asyncio
import json
import socket

import aiohttp
import yaml

import mitski.dashboard.auth as auth
from mitski.core import logs


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


PIN = "kitty-123"
POST = {"X-Mitski": "1"}


async def serve(world, pin=PIN):
    auth.ITERATIONS = 1000
    cfg = world.app.cfg
    cfg.DASHBOARD = True
    cfg.DASHBOARD_PORT = free_port()
    await world.app.dashboard.start()
    if pin:
        world.app.dashboard.auth.set_pin(pin)
    base = f"http://127.0.0.1:{cfg.DASHBOARD_PORT}"
    session = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))
    return base, session


async def login(s, base, pin=PIN):
    async with s.post(f"{base}/api/auth/login", json={"pin": pin}, headers=POST) as r:
        return r.status, r.headers.get("Set-Cookie", ""), await r.json()


async def test_the_first_visit_chooses_a_pin_only_from_this_pc(world):
    base, s = await serve(world, pin=None)
    try:
        async with s.get(f"{base}/") as r:
            assert "mitski · log in" in await r.text()
        async with s.get(f"{base}/api/auth/state") as r:
            assert await r.json() == {"pin_set": False, "can_set": True, "logged_in": False, "pin_min": 6}
        async with s.post(f"{base}/api/auth/setup", json={"pin": "12345"}, headers=POST) as r:
            assert r.status == 400 and "at least 6" in (await r.json())["error"]
        world.app.dashboard._from_this_pc = staticmethod(lambda request: False)
        async with s.post(f"{base}/api/auth/setup", json={"pin": "123456"}, headers=POST) as r:
            assert r.status == 403
        world.app.dashboard._from_this_pc = staticmethod(lambda request: True)
        async with s.post(f"{base}/api/auth/setup", json={"pin": "123456"}, headers=POST) as r:
            assert r.status == 200 and "SameSite=Strict" in r.headers["Set-Cookie"]
        async with s.get(f"{base}/api/summary") as r:
            assert r.status == 200
        async with s.post(f"{base}/api/auth/setup", json={"pin": "999999"}, headers=POST) as r:
            assert r.status == 409
        stored = json.loads(world.app.cfg.paths.data_file("dashboard.json").read_text(encoding="utf-8"))
        assert "123456" not in json.dumps(stored) and stored["pin"]["algo"] == "pbkdf2_sha256"
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_it_needs_the_pin_the_right_host_and_its_header(world):
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/summary") as r:
            assert r.status == 401
        async with s.get(f"{base}/api/summary", headers={"Host": "evil.example:5120"}) as r:
            assert r.status == 403
        async with s.post(f"{base}/api/auth/login", json={"pin": PIN}) as r:
            assert r.status == 403
        status, _, body = await login(s, base, "wrong-pin")
        assert status == 401 and body["error"] == "wrong PIN"
        status, cookie, _ = await login(s, base)
        assert status == 200 and "HttpOnly" in cookie and "SameSite=Strict" in cookie
        async with s.get(f"{base}/") as r:
            assert "mitski · dashboard" in await r.text()
        async with s.get(f"{base}/api/summary") as r:
            assert r.status == 200 and (await r.json())["prefix"] == "!"
        async with s.post(f"{base}/api/command", json={"text": "mood"}) as r:
            assert r.status == 403
        async with s.post(f"{base}/api/auth/logout", json={}, headers=POST) as r:
            assert r.status == 200
        async with s.get(f"{base}/api/summary") as r:
            assert r.status == 401
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_wrong_guesses_are_slowed_down(world):
    base, s = await serve(world)
    try:
        for _ in range(auth.TRIES):
            assert (await login(s, base, "nope-nope"))[0] == 401
        status, _, body = await login(s, base)
        assert status == 429 and "too many wrong tries" in body["error"]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_changing_the_pin_logs_out_every_other_browser(world):
    base, s = await serve(world)
    other = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))
    try:
        await login(s, base)
        await login(other, base)
        async with s.post(f"{base}/api/auth/pin", json={"current": "wrong", "pin": "new-pin-1"}, headers=POST) as r:
            assert r.status == 401
        async with s.post(f"{base}/api/auth/pin", json={"current": PIN, "pin": "short"}, headers=POST) as r:
            assert r.status == 400
        async with s.post(f"{base}/api/auth/pin", json={"current": PIN, "pin": "new-pin-1"}, headers=POST) as r:
            assert r.status == 200
        async with s.get(f"{base}/api/summary") as r:
            assert r.status == 200
        async with other.get(f"{base}/api/summary") as r:
            assert r.status == 401
        assert (await login(other, base))[0] == 401
        assert (await login(other, base, "new-pin-1"))[0] == 200
    finally:
        await s.close()
        await other.close()
        await world.app.dashboard.stop()


async def test_every_page_has_its_data(world):
    base, s = await serve(world)
    world.app.memory.people[str(world.people["anna"].id)] = world.app.memory._migrate({"name": "anna", "last_seen": 1})
    world.app.activity.note("messages", 3)
    world.app.activity.note("replies")
    try:
        await login(s, base)
        for path in ("summary", "timeline", "stats", "config", "help", "people", "servers", "logs"):
            async with s.get(f"{base}/api/{path}") as r:
                assert r.status == 200, path
        async with s.get(f"{base}/api/summary") as r:
            summary = await r.json()
        assert summary["messages_24h"] == 3 and summary["replies_24h"] == 1 and summary["people"] == 1
        async with s.get(f"{base}/api/timeline") as r:
            rows = (await r.json())["rows"]
        assert len(rows) == 144 and rows[-1]["messages"] == 3
        async with s.get(f"{base}/api/people?q=ann") as r:
            assert [p["name"] for p in (await r.json())["people"]] == ["anna"]
        async with s.get(f"{base}/api/servers") as r:
            assert (await r.json())["servers"][0]["name"] == "the server"
        async with s.get(f"{base}/api/config") as r:
            keys = {o["key"] for sec in (await r.json())["sections"] for o in sec["options"]}
        assert "DASHBOARD" in keys and "TOKEN" not in keys and "DASHBOARD_TOKEN" not in keys
        async with s.get(f"{base}/static/app.js") as r:
            assert r.status == 200
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_commands_run_like_her_owner_would_in_discord(world):
    base, s = await serve(world)
    try:
        await login(s, base)
        async with s.post(f"{base}/api/command", json={"text": "help"}, headers=POST) as r:
            out = (await r.json())["out"]
        assert out and "commands" in out[0]
        async with s.post(f"{base}/api/command", json={"text": "!stats"}, headers=POST) as r:
            assert (await r.json())["out"][0].startswith("up ")
        async with s.post(f"{base}/api/command", json={"text": "mute"}, headers=POST) as r:
            assert "only works in a discord channel" in (await r.json())["out"][0]
        async with s.post(f"{base}/api/command", json={"text": "nonsense"}, headers=POST) as r:
            assert "no command like that" in (await r.json())["out"][0]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_settings_are_saved_to_the_config_and_live(world):
    base, s = await serve(world)
    cfg = world.app.cfg
    blocked = 999999999999999999
    cfg.ignored.add(blocked)
    try:
        await login(s, base)
        async with s.post(f"{base}/api/config", json={"key": "TYPO_CHANCE", "value": 0.07}, headers=POST) as r:
            assert (await r.json())["value"] == 0.07
        assert cfg.TYPO_CHANCE == 0.07
        async with s.post(
            f"{base}/api/config", json={"key": "IGNORE_USERS", "value": [123456789012345678]}, headers=POST
        ) as r:
            assert r.status == 200
        saved = yaml.safe_load(cfg.paths.config.read_text(encoding="utf-8"))
        assert saved["TYPO_CHANCE"] == 0.07 and saved["IGNORE_USERS"] == [123456789012345678]
        assert 123456789012345678 in cfg.ignored and blocked in cfg.ignored
        async with s.post(f"{base}/api/config", json={"key": "COMMAND_PREFIX", "value": "a b"}, headers=POST) as r:
            assert r.status == 400
        async with s.post(f"{base}/api/config", json={"key": "NOPE", "value": 1}, headers=POST) as r:
            assert r.status == 400
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_live_log_streams_what_she_logs(world):
    base, s = await serve(world)
    try:
        await login(s, base)
        async with s.get(f"{base}/api/stream") as r:
            await asyncio.sleep(0)
            logs.get("pipeline").warning("hello from the test")
            line = b""
            while b"hello from the test" not in line:
                line = await asyncio.wait_for(r.content.readline(), 5)
        item = json.loads(line.decode().removeprefix("data: "))
        assert item["name"] == "pipeline" and item["level"] == "WARNING"
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_off_by_default(world):
    await world.app.dashboard.start()
    assert world.app.dashboard.runner is None


async def test_people_sort_by_any_column_either_way(world):
    base, s = await serve(world)
    memory = world.app.memory
    for name, talks, last in (("cara", 5, 30), ("Anna", 50, 10), ("bob", 20, 20)):
        memory.people[str(len(memory.people) + 1)] = memory._migrate(
            {"name": name, "talks": talks, "first_seen": 0, "last_seen": last}
        )
    try:
        await login(s, base)

        async def names(query):
            async with s.get(f"{base}/api/people?{query}") as r:
                return [p["name"] for p in (await r.json())["people"]]

        assert await names("") == ["cara", "bob", "Anna"]
        assert await names("sort=talks&dir=desc") == ["Anna", "bob", "cara"]
        assert await names("sort=talks&dir=asc") == ["cara", "bob", "Anna"]
        assert await names("sort=name&dir=asc") == ["Anna", "bob", "cara"]
        assert await names("sort=name&dir=desc") == ["cara", "bob", "Anna"]
        assert await names("sort=evil&dir=asc") == ["Anna", "bob", "cara"]
    finally:
        await s.close()
        await world.app.dashboard.stop()
