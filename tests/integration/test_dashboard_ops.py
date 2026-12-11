import asyncio
import socket
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import aiohttp
import discord
import pytest

import mitski.dashboard.auth as auth
from mitski.dashboard import views
from mitski.testing.fakes import FakeChannel, FakeDM, FakeMessage, FakeRelationship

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


class FakeCaptcha(Exception):
    service = "hcaptcha"
    sitekey = "a-site-key"
    rqdata = "some-rqdata"
    rqtoken = "some-rqtoken"
    should_serve_invisible = False


class Refused:
    status = 400
    reason = "refused"


class FakeHttp:
    def __init__(self, form=None, onboarding=None):
        self.form = form
        self.onboarding = onboarding
        self.accepted = None
        self.requests = []
        self.refuse_post = False

    async def get_member_verification(self, gid):
        if self.form is None:
            raise discord.NotFound(SimpleNamespace(status=404, reason="unknown"), "no form")
        return self.form

    async def get_guild_onboarding(self, gid):
        return self.onboarding or {"enabled": False, "prompts": []}

    async def accept_member_verification(self, gid, version=None, form_fields=None):
        self.accepted = (gid, version, form_fields)
        return {"application_status": "SUBMITTED"}

    async def request(self, route, json=None):
        self.requests.append((route.method, route.path, json))
        if route.method == "POST" and self.refuse_post:
            raise discord.HTTPException(Refused(), "already answered")


def onboarding():
    return {
        "enabled": True,
        "mode": 0,
        "responses": ["21"],
        "prompts": [
            {
                "id": "1",
                "type": 0,
                "title": "are you 13 and above?",
                "single_select": True,
                "required": True,
                "in_onboarding": True,
                "options": [{"id": "11", "title": "yes", "emoji": {"id": None, "name": "🥰"}}],
            },
            {
                "id": "2",
                "type": 1,
                "title": "notifications",
                "single_select": False,
                "required": False,
                "in_onboarding": False,
                "options": [
                    {"id": "21", "title": "vc calls", "description": None, "emoji": {"id": "5", "name": "vc"}},
                    {"id": "22", "title": "game nights", "emoji": None},
                ],
            },
        ],
    }


async def test_a_captcha_waits_for_someone_on_the_dashboard(world):
    dash = world.app.dashboard
    with pytest.raises(FakeCaptcha):
        await dash.captchas.solve(FakeCaptcha())
    base, s = await serve(world)
    try:
        assert world.client.captcha_handler == dash.captchas.solve
        solving = asyncio.create_task(dash.captchas.solve(FakeCaptcha()))
        await asyncio.sleep(0.05)
        async with s.get(f"{base}/api/captchas") as r:
            [c] = (await r.json())["captchas"]
        assert c["sitekey"] == "a-site-key" and c["rqdata"] == "some-rqdata" and "future" not in c
        async with s.post(f"{base}/api/captchas/{c['id']}", json={"token": "solved-token"}, headers=POST) as r:
            assert r.status == 200
        assert await solving == "solved-token"
        async with s.post(f"{base}/api/captchas/{c['id']}", json={"token": "again"}, headers=POST) as r:
            assert r.status == 404
        giving_up = asyncio.create_task(dash.captchas.solve(FakeCaptcha()))
        await asyncio.sleep(0.05)
        [c] = dash.captchas.listing()
        async with s.post(f"{base}/api/captchas/{c['id']}", json={"token": None}, headers=POST) as r:
            assert r.status == 200
        with pytest.raises(discord.ClientException):
            await giving_up
        assert dash.captchas.listing() == []
    finally:
        await s.close()
        await dash.stop()


async def test_joining_goes_through_the_rules_and_onboarding(world):
    guild = world.guild
    http = FakeHttp(
        {
            "version": "2024-01-01",
            "description": "welcome",
            "form_fields": [
                {"field_type": "TERMS", "label": "rules", "values": ["be nice"], "required": True},
                {"field_type": "TEXT_INPUT", "label": "why are you here", "required": True},
            ],
        },
        onboarding(),
    )
    world.client.http = http

    async def accept_invite(url):
        assert url == "https://discord.gg/abc"
        return SimpleNamespace(guild=guild)

    world.client.accept_invite = accept_invite
    base, s = await serve(world)

    async def onboard(body):
        async with s.post(f"{base}/api/servers/{guild.id}/onboard", json=body, headers=POST) as r:
            return r.status

    try:
        async with s.post(f"{base}/api/servers/join", json={"url": "https://discord.gg/abc"}, headers=POST) as r:
            joined = await r.json()
        assert joined["guild"]["name"] == "the server" and joined["errors"] == [] and not joined["onboarded"]
        assert [f["field_type"] for f in joined["verification"]["fields"]] == ["TERMS", "TEXT_INPUT"]
        first, second = joined["onboarding"]["prompts"]
        assert first["before_joining"] and first["single"] and not second["before_joining"] and second["dropdown"]
        assert first["options"][0]["emoji"] == "🥰" and first["options"][0]["emoji_img"] == ""
        assert second["options"][0]["emoji_img"] == "https://cdn.discordapp.com/emojis/5.png?size=32"
        assert joined["onboarding"]["chosen"] == ["21"]

        seen = {"prompts_seen": {"1": 1000}, "options_seen": {"11": 1000}}
        assert await onboard({"options": ["11"], **seen, "first": True}) == 200
        method, path, payload = http.requests[-1]
        assert method == "POST" and path.endswith("/onboarding-responses")
        assert payload == {
            "onboarding_responses": ["11"],
            "onboarding_prompts_seen": {"1": 1000},
            "onboarding_responses_seen": {"11": 1000},
        }

        body = {"version": "2024-01-01", "fields": joined["verification"]["fields"], "answers": {"1": "my friends"}}
        async with s.post(f"{base}/api/servers/{guild.id}/verify", json=body, headers=POST) as r:
            assert (await r.json())["status"] == "SUBMITTED"
        _, version, fields = http.accepted
        assert version == "2024-01-01" and fields[0]["response"] is True and fields[1]["response"] == "my friends"

        assert await onboard({"options": ["11", "22"], "prompts_seen": {"2": 2000}, "options_seen": {}}) == 200
        assert http.requests[-1][0] == "PUT" and http.requests[-1][2]["onboarding_responses"] == ["11", "22"]

        http.refuse_post = True
        assert await onboard({"options": ["11"], **seen, "first": True}) == 200
        assert [m for m, _, _ in http.requests[-2:]] == ["POST", "PUT"]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_leaving_a_server_takes_its_channels_off_her_list(world):
    cfg, guild, channel = world.app.cfg, world.guild, world.channel
    cfg.save_list("CHANNELS", [channel.id, 42])
    cfg.refresh_live("CHANNELS")
    guild.text_channels = guild.channels

    async def leave():
        world.client.guilds.remove(guild)

    guild.leave = leave
    base, s = await serve(world)
    try:
        async with s.post(f"{base}/api/servers/{guild.id}/leave", json={}, headers=POST) as r:
            assert await r.json() == {"left": "the server", "channels_dropped": 1}
        assert cfg.saved_list("CHANNELS") == [42]
        assert channel.id not in cfg.channels and 42 in cfg.channels
        async with s.post(f"{base}/api/servers/{guild.id}/leave", json={}, headers=POST) as r:
            assert r.status == 400 and "isn't in that server" in (await r.json())["error"]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_her_dms_can_be_read_and_written_to(world):
    anna = world.people["anna"]
    dm = FakeDM(world.client, anna)
    anna.dm_channel = dm
    world.client.private_channels.append(dm)
    hi = FakeMessage(dm, anna, "hey are you there")
    FakeMessage(dm, world.her, "ya whats up")
    dm.last_message_id = hi.id
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/dms") as r:
            [row] = (await r.json())["dms"]
        assert row["id"] == str(dm.id) and row["name"] == "anna" and not row["group"]
        async with s.get(f"{base}/api/dms/{dm.id}") as r:
            msgs = (await r.json())["messages"]
        assert [(m["text"], m["mine"]) for m in msgs] == [("hey are you there", False), ("ya whats up", True)]
        async with s.get(f"{base}/api/dms/user/{anna.id}") as r:
            assert (await r.json())["channel"] == str(dm.id)
        async with s.post(f"{base}/api/dms/send", json={"channel": str(dm.id), "text": "hiii"}, headers=POST) as r:
            assert r.status == 200
        assert world.sent_text()[-1] == "hiii" and "hiii" in world.app.state.recent_said[dm.id]
        async with s.post(f"{base}/api/dms/send", json={"channel": str(dm.id), "text": "  "}, headers=POST) as r:
            assert r.status == 400
        async with s.post(f"{base}/api/dms/send", json={"channel": str(dm.id), "text": "x" * 2001}, headers=POST) as r:
            assert r.status == 400
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_her_servers_and_channels_can_be_browsed_and_written_to(world):
    anna = world.people["anna"]
    hi = FakeMessage(world.channel, anna, f"hey <@{world.her.id}> look")
    hi.mentions = [world.her]
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/browse") as r:
            [server] = (await r.json())["servers"]
        assert server["id"] == str(world.guild.id) and server["mode"] == "safe"
        [chan] = [c for c in server["channels"] if c["id"] == str(world.channel.id)]
        assert chan["can_read"] and chan["can_send"] and chan["hers"]
        async with s.get(f"{base}/api/browse/{world.channel.id}") as r:
            [msg] = (await r.json())["messages"]
        assert msg["text"] == f"hey <@{world.her.id}> look" and msg["shown"] == "hey @mitski look"
        body = {"channel": str(world.channel.id), "text": "omg hi", "reply_to": str(hi.id)}
        async with s.post(f"{base}/api/browse/send", json=body, headers=POST) as r:
            assert r.status == 200
        sent = world.client.sent[-1]
        assert sent.content == "omg hi" and sent.reference.message_id == hi.id
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_friends_requests_and_blocking(world):
    anna, bob = world.people["anna"], world.people["bob"]
    cara = world.person("cara")
    FakeRelationship(world.client, anna)
    FakeRelationship(world.client, bob, discord.RelationshipType.friend)
    base, s = await serve(world)

    async def act(user, action):
        async with s.post(f"{base}/api/friends/{user.id}", json={"action": action}, headers=POST) as r:
            return r.status, await r.json()

    try:
        async with s.get(f"{base}/api/friends") as r:
            rows = (await r.json())["relationships"]
        assert [(x["user"]["name"], x["type"]) for x in rows] == [("anna", "incoming_request"), ("bob", "friend")]
        assert (await act(anna, "accept"))[1]["result"] == "accepted anna"
        assert world.client.get_relationship(anna.id).type == discord.RelationshipType.friend
        assert (await act(bob, "unfriend"))[1]["result"] == "unfriended bob"
        assert world.client.get_relationship(bob.id) is None
        status, _ = await act(cara, "block")
        assert status == 200 and cara.blocked and cara.id in world.app.cfg.ignored
        await act(cara, "unblock")
        assert not cara.blocked
        assert (await act(world.owner, "block"))[1]["result"] == "can't block the owner"
        assert (await act(bob, "accept"))[0] == 400
        assert (await act(anna, "explode"))[0] == 400
    finally:
        await s.close()
        await world.app.dashboard.stop()


def test_emoji_are_counted_with_custom_ones_as_pictures(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    world.client.emojis = [SimpleNamespace(name="pog", id=123456789012345678)]
    start = datetime.now(UTC) - timedelta(minutes=30)
    lines = ["lmao 😭😭", "<:pog:123456789012345678> nice", "😭 <a:dance:223456789012345678>", "at 12:30:45 :pog:"]
    for i, text in enumerate(lines):
        msg = FakeMessage(world.channel, world.her, text)
        msg.created_at = start + timedelta(seconds=i)
        app.chatlog.keep(msg)
    found = {e["e"]: e for e in views.emoji_counts(app, "her", 30)}
    assert found["😭"]["n"] == 3 and found["😭"]["img"] == ""
    assert found[":pog:"] == {
        "e": ":pog:",
        "n": 2,
        "img": "https://cdn.discordapp.com/emojis/123456789012345678.png?size=64",
    }
    assert found[":dance:"]["img"] == "" and set(found) == {"😭", ":pog:", ":dance:"}


def test_a_backup_has_her_data_but_not_training_data_and_keeps_five(world):
    app = world.app
    app.cfg.CHAT_HISTORY = app.cfg.MEMORY = True
    app.chatlog.open()
    FakeMessage(world.channel, world.her, "a line worth keeping")
    app.chatlog.keep(world.channel.messages[-1])
    data = app.cfg.paths.data_file("x").parent
    (data / "feelings.json").write_text('{"anna": 1}', encoding="utf-8")
    (data / "train.jsonl").write_text("{}\n", encoding="utf-8")
    folder = data / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    for day in range(1, 7):
        (folder / f"mitski-2020010{day}-000000.zip").write_bytes(b"old")
    made = views.backup(app)
    kept = sorted(f.name for f in folder.glob("mitski-*.zip"))
    assert len(kept) == 5 and made["name"] in kept and "mitski-20200101-000000.zip" not in kept
    with zipfile.ZipFile(folder / made["name"]) as zf:
        names = set(zf.namelist())
        assert "feelings.json" in names and "train.jsonl" not in names
        dbs = [n for n in names if n.endswith(".db")]
        assert dbs
        zf.extract(dbs[0], folder / "check")
    db = sqlite3.connect(folder / "check" / dbs[0])
    try:
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()
    assert {f["name"] for f in views.data_files(app)} >= {"feelings.json"}


async def test_health_and_saving_from_the_dashboard(world, monkeypatch):
    async def ping(http, url, path):
        return {"state": "ok" if url else "off", "ms": 3 if url else None, "detail": "200" if url else "not set"}

    monkeypatch.setattr(views, "_ping", ping)
    base, s = await serve(world)
    try:
        async with s.post(f"{base}/api/save", json={}, headers=POST) as r:
            assert r.status == 200
        async with s.get(f"{base}/api/health") as r:
            h = await r.json()
        assert h["services"][0]["name"] == "discord" and h["last_save"]
        assert {"files", "backups", "problems"} <= set(h)
        async with s.get(f"{base}/api/emoji?who=her&days=7") as r:
            assert (await r.json())["emoji"] == []
        async with s.get(f"{base}/static/ops.js") as r:
            assert r.status == 200
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_discord_page_gets_every_setting_and_the_pace_in_one_go(world):
    memes = FakeChannel(world.client, world.guild, "memes")
    world.app.pace.set(world.guild.id, 5)
    world.app.pace.set(memes.id, -2)
    world.app.cfg.muted.add(memes.id)
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/browse") as r:
            data = await r.json()
        [server] = data["servers"]
        assert data["pace"] == {"default": 0.0, "low": -30.0, "high": 120.0}
        assert server["pace"] == 5 and server["her_channels"] == 1 and server["media"] == "strict"
        assert {"voice_excluded", "sleep_excluded", "no_delay", "away", "members"} <= set(server)
        by_id = {c["id"]: c for c in server["channels"]}
        assert by_id[str(memes.id)]["pace"] == -2 and by_id[str(memes.id)]["muted"]
        assert by_id[str(world.channel.id)]["pace"] is None and not by_id[str(world.channel.id)]["muted"]
        async with s.get(f"{base}/api/servers") as r:
            assert (await r.json())["servers"][0]["pace"] == 5
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_panel_can_mute_a_channel_and_set_its_pace(world):
    base, s = await serve(world)
    try:
        for text in (f"mute {world.channel.id}", f"pace 12 {world.channel.id}"):
            async with s.post(f"{base}/api/command", json={"text": text}, headers=POST) as r:
                assert r.status == 200, text
        assert world.channel.id in world.app.cfg.muted and world.app.pace.own(world.channel.id) == 12
        async with s.post(f"{base}/api/command", json={"text": "mute"}, headers=POST) as r:
            assert "only works in a discord channel" in (await r.json())["out"][0]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_overview_shows_what_she_still_has_to_answer(world):
    anna = world.people["anna"]
    msg = FakeMessage(world.channel, anna, "mitski u there?", mentions=[world.her])
    world.app.state.waiting[(world.channel.id, anna.id)] = msg
    world.app.pace.set(world.channel.id, 3)
    base, s = await serve(world)
    try:
        async with s.get(f"{base}/api/queue") as r:
            [row] = (await r.json())["waiting"]
        assert row["author"] == "anna" and row["channel"] == world.channel.name and row["to_her"]
        assert row["pace"] == "+3m" and row["eta"] == "taking her time here (3 min slower)"
        assert row["guild_id"] == str(world.guild.id) and not row["dm"]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_the_new_pages_are_served(world):
    base, s = await serve(world)
    try:
        async with s.post(f"{base}/api/auth/login", json={"pin": "kitty-123"}, headers=POST) as r:
            assert r.status == 200
        async with s.get(f"{base}/") as r:
            page = await r.text()
        for script in ("discord.js", "jump.js", "ops.js", "pages.js"):
            assert f'src="/static/{script}?v=' in page, script
            async with s.get(f"{base}/static/{script}") as r:
                assert r.status == 200, script
        assert "browse.js" not in page and 'id="page-discord"' in page and 'id="jumper"' in page
    finally:
        await s.close()
        await world.app.dashboard.stop()
