import socket
from datetime import UTC, datetime
from types import SimpleNamespace

import aiohttp
import discord

import mitski.dashboard.auth as auth
import mitski.dashboard.gate as gate_module
from mitski.dashboard.gate import find_component

POST = {"X-Mitski": "1"}
BOT = {"id": "900000000000000001", "username": "verifybot", "bot": True, "avatar": "abc"}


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


class Msg:
    def __init__(self, channel, data):
        self.id = int(data["id"])
        self.channel = channel
        self.guild = getattr(channel, "guild", None)
        self.reacted = []

    async def add_reaction(self, emoji):
        self.reacted.append(("add", emoji))

    async def remove_reaction(self, emoji, member):
        self.reacted.append(("remove", emoji))


class State:
    def __init__(self, world):
        self.world = world
        self.parsed = []
        self.made = {}
        self.parsers = {"MESSAGE_CREATE": self.parsed.append, "MESSAGE_UPDATE": self.parsed.append}

    def _get_guild_channel(self, data):
        return self.world.client.get_channel(int(data["channel_id"])), None

    def create_message(self, channel, data):
        msg = Msg(channel, data)
        self.made[msg.id] = msg
        return msg


class Http:
    def __init__(self, history):
        self.history = history

    async def logs_from(self, channel_id, limit):
        return list(reversed(self.history))[:limit]


class TextInput:
    def __init__(self, label, required=True):
        self.label = label
        self.style = SimpleNamespace(name="short")
        self.placeholder = "the code"
        self.required = required
        self.min_length = 4
        self.max_length = 8
        self.answered = None

    def answer(self, value):
        self.answered = value


class SlashCommand:
    def __init__(self):
        self.name = "verify"
        self.description = "verify yourself"
        self.application = SimpleNamespace(name="Captcha bot")
        self.options = [
            SimpleNamespace(
                name="code", description="the code", required=True, type=SimpleNamespace(name="string"), choices=[]
            )
        ]
        self.used = []

    def is_group(self):
        return False

    async def __call__(self, channel, **kwargs):
        self.used.append((channel, kwargs))
        return SimpleNamespace(successful=True)


def panel(world):
    return {
        "id": "910000000000000001",
        "channel_id": str(world.channel.id),
        "guild_id": str(world.guild.id),
        "author": BOT,
        "content": "",
        "embeds": [{"title": "Get Verified", "description": "click below", "color": 5793266}],
        "components": [
            {
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "Verify", "custom_id": "verify:start"},
                    {"type": 2, "style": 5, "label": "Website", "url": "https://example.com/verify"},
                    {"type": 2, "style": 2, "label": "Off", "custom_id": "off", "disabled": True},
                ],
            },
            {
                "type": 1,
                "components": [
                    {
                        "type": 3,
                        "custom_id": "age",
                        "options": [{"label": "18+", "value": "adult"}, {"label": "13-17", "value": "teen"}],
                    }
                ],
            },
        ],
        "reactions": [{"emoji": {"id": None, "name": "✅"}, "count": 1221, "me": False}],
    }


def ephemeral_captcha(world):
    return {
        "id": "920000000000000001",
        "channel_id": str(world.channel.id),
        "guild_id": str(world.guild.id),
        "author": BOT,
        "flags": 64 | 1 << 15,
        "interaction_metadata": {"user": {"id": str(world.her.id)}, "name": "verify"},
        "components": [
            {
                "type": 17,
                "components": [
                    {"type": 10, "content": "pick the word in the picture"},
                    {"type": 12, "items": [{"media": {"url": "https://cdn.example/captcha.png"}}]},
                    {
                        "type": 9,
                        "components": [{"type": 10, "content": "it's this one"}],
                        "accessory": {"type": 2, "style": 1, "label": "apple", "custom_id": "captcha:apple"},
                    },
                ],
            }
        ],
    }


def setup(world, monkeypatch):
    state = State(world)
    world.client._connection = state
    world.client.http = Http([panel(world)])
    world.guild.text_channels = world.guild.channels
    world.guild.verification_level = discord.VerificationLevel.high
    used = []

    async def wrapped(state_, nonce, kind, name, channel, data, **kwargs):
        used.append((kind.name, channel, data, kwargs.get("message")))
        return SimpleNamespace(successful=True)

    monkeypatch.setattr(gate_module, "_wrapped", wrapped)
    return state, used


def test_a_component_is_found_in_old_rows_and_new_layouts():
    rows = panel(SimpleNamespace(channel=SimpleNamespace(id=1), guild=SimpleNamespace(id=2)))["components"]
    assert find_component(rows, "age")["type"] == 3
    v2 = [{"type": 17, "components": [{"type": 9, "accessory": {"type": 2, "custom_id": "x"}}]}]
    assert find_component(v2, "x")["type"] == 2 and find_component(v2, "nope") is None


async def test_the_verify_channel_can_be_clicked_through_as_her(world, monkeypatch):
    state, used = setup(world, monkeypatch)
    base, s = await serve(world)
    gate = world.app.dashboard.gate

    async def post(path, body):
        async with s.post(f"{base}{path}", json=body, headers=POST) as r:
            return r.status, await r.json()

    try:
        async with s.get(f"{base}/api/gate/{world.guild.id}") as r:
            g = await r.json()
        assert g["verification"]["level"] == "high"
        assert [n["text"] for n in g["verification"]["needs"]][-1] == "in the server for 10 minutes"
        [ch] = g["channels"]
        [m] = ch["messages"]
        assert m["embeds"][0]["title"] == "Get Verified" and m["author"]["bot"] and m["reactions"][0]["count"] == 1221

        status, body = await post("/api/gate/use", {"message": m["id"], "custom_id": "verify:start"})
        assert status == 200 and body["ok"] is True
        kind, channel, data, message = used[-1]
        assert kind == "component" and channel is world.channel and message.id == int(m["id"])
        assert data == {"component_type": 2, "custom_id": "verify:start"}

        assert (await post("/api/gate/use", {"message": m["id"], "custom_id": ""}))[0] == 400
        assert (await post("/api/gate/use", {"message": m["id"], "custom_id": "off"}))[0] == 400
        assert (await post("/api/gate/use", {"message": m["id"], "custom_id": "age", "values": ["nope"]}))[0] == 400
        assert (await post("/api/gate/use", {"message": m["id"], "custom_id": "age", "values": ["adult"]}))[0] == 200
        assert used[-1][2] == {"component_type": 3, "custom_id": "age", "values": ["adult"]}
        assert len(used) == 2

        status, body = await post("/api/gate/react", {"message": m["id"], "name": "✅", "id": None, "on": True})
        assert status == 200 and body["message"]["reactions"][0] == {
            "name": "✅",
            "id": None,
            "animated": False,
            "count": 1222,
            "me": True,
        }
        assert state.made[int(m["id"])].reacted == [("add", "✅")]
        assert (await post("/api/gate/react", {"message": m["id"], "name": "🍕", "on": True}))[0] == 400

        assert (await post("/api/gate/send", {"channel": str(world.channel.id), "text": "!verify"}))[0] == 200
        assert world.sent_text()[-1] == "!verify"

        assert gate._watched(world.guild.id)
    finally:
        await s.close()
        await world.app.dashboard.stop()
    assert state.parsers["MESSAGE_CREATE"] == state.parsed.append


async def test_what_a_bot_shows_only_her_comes_to_the_dashboard(world, monkeypatch):
    state, used = setup(world, monkeypatch)
    base, s = await serve(world)
    gate = world.app.dashboard.gate
    try:
        state.parsers["MESSAGE_CREATE"](ephemeral_captcha(world))
        stranger = {**panel(world), "id": "930000000000000001", "author": {"id": "5", "username": "anna"}}
        state.parsers["MESSAGE_CREATE"](stranger)
        old_dm = {"id": "940000000000000001", "channel_id": "77", "author": BOT, "content": "an old bot dm"}
        dm_id = discord.utils.time_snowflake(datetime.now(UTC))
        dm = {"id": str(dm_id), "channel_id": "77", "author": BOT, "content": "solve this captcha"}
        state.parsers["MESSAGE_CREATE"](old_dm)
        state.parsers["MESSAGE_CREATE"](dm)
        assert len(state.parsed) == 4
        assert list(gate.caught) == [920000000000000001, 940000000000000001, dm_id]

        async with s.get(f"{base}/api/gate/{world.guild.id}") as r:
            replies = (await r.json())["replies"]
        assert [m["id"] for m in replies] == ["920000000000000001", str(dm_id)]
        captcha = replies[0]
        assert captcha["ephemeral"] and captcha["v2"] and captcha["used"] == "verify"

        async with s.post(
            f"{base}/api/gate/use", json={"message": captcha["id"], "custom_id": "captcha:apple"}, headers=POST
        ) as r:
            assert r.status == 200
        assert used[-1][2] == {"component_type": 2, "custom_id": "captcha:apple"}

        update = {"id": "920000000000000001", "channel_id": str(world.channel.id), "content": "you're verified!"}
        state.parsers["MESSAGE_UPDATE"](update)
        card = gate.card(920000000000000001)
        assert card["content"] == "you're verified!" and card["ephemeral"]
    finally:
        await s.close()
        await world.app.dashboard.stop()


async def test_forms_and_slash_commands_are_answered_on_the_dashboard(world, monkeypatch):
    setup(world, monkeypatch)
    base, s = await serve(world)
    gate = world.app.dashboard.gate
    code = TextInput("type the code")
    submitted = []

    async def submit():
        submitted.append(code.answered)
        return SimpleNamespace(successful=True)

    modal = SimpleNamespace(
        id=55,
        title="Verification",
        application=SimpleNamespace(name="Captcha bot"),
        components=[SimpleNamespace(children=[code])],
        submit=submit,
    )
    command = SlashCommand()

    async def application_commands():
        return [command]

    world.channel.application_commands = application_commands

    async def post(path, body):
        async with s.post(f"{base}{path}", json=body, headers=POST) as r:
            return r.status, await r.json()

    try:
        gate.modal(modal)
        async with s.get(f"{base}/api/gate/{world.guild.id}") as r:
            [form] = (await r.json())["modals"]
        assert form["title"] == "Verification" and form["app"] == "Captcha bot" and not form["partial"]
        assert form["fields"][0]["key"] == "0.0" and form["fields"][0]["max"] == 8

        assert (await post("/api/modals/55", {"values": {"0.0": ""}}))[0] == 400
        assert (await post("/api/modals/55", {"values": {"0.0": "ab"}}))[0] == 400
        status, body = await post("/api/modals/55", {"values": {"0.0": "X7KQ"}})
        assert status == 200 and body["ok"] is True and submitted == ["X7KQ"]
        assert (await post("/api/modals/55", {"values": {"0.0": "X7KQ"}}))[0] == 400

        async with s.get(f"{base}/api/gate/commands/{world.channel.id}") as r:
            [cmd] = (await r.json())["commands"]
        assert cmd["path"] == "verify" and cmd["options"][0]["required"]
        body = {"channel": str(world.channel.id), "path": "verify", "options": {}}
        assert (await post("/api/gate/command", body))[0] == 400
        body["options"] = {"code": "X7KQ"}
        assert (await post("/api/gate/command", body))[0] == 200
        assert command.used == [(world.channel, {"code": "X7KQ"})]
    finally:
        await s.close()
        await world.app.dashboard.stop()


def test_nothing_is_kept_while_the_dashboard_is_off(world):
    gate = world.app.dashboard.gate
    gate.seen(ephemeral_captcha(world))
    assert not gate.caught
    gate.modal(SimpleNamespace(id=1, title="x", components=[]))
    assert not gate.modals
