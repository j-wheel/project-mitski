import asyncio
import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from discord import utils as discord_utils

from mitski.social import device as dev
from mitski.social.routine import ASLEEP, BUSY, GAMING, Spell

PROPS = {
    "web": {"os": "Windows", "browser": "Chrome", "browser_version": "159.0.0.0", "browser_user_agent": "Chrome UA"},
    "windows": {"os": "Windows", "browser": "Discord Client", "browser_version": "37.0.0", "browser_user_agent": "UA"},
    "ios": {"os": "iOS", "browser": "Discord iOS", "browser_version": "", "browser_user_agent": ""},
    "mac": {"os": "Mac OS X", "browser": "Discord Client", "browser_version": "37.0.0", "browser_user_agent": "UA"},
    "linux": {"os": "Linux", "browser": "Discord Client", "browser_version": "37.0.0", "browser_user_agent": "UA"},
    "embedded": {"os": "Windows", "browser": "Discord Embedded", "browser_user_agent": "Discord Embedded/1.8"},
}


@pytest.fixture
def api(monkeypatch):
    asked = []

    async def get_api_properties(session, kind, *, proxy=None, proxy_auth=None):
        asked.append(kind)
        if kind not in PROPS:
            raise RuntimeError("down")
        return dict(PROPS[kind]), {"is_fast_connect": False}, f"encoded-{kind}"

    monkeypatch.setattr(discord_utils.Headers, "get_api_properties", staticmethod(get_api_properties))
    return asked


class FakeWS:
    def __init__(self):
        self.closed_with = None

    async def close(self, code=1000):
        self.closed_with = code


def app_with(mode="auto", home="pc", spell=None, cap=6, gaming=""):
    cfg = SimpleNamespace(SESSION_CLIENT=mode, SESSION_HOME=home, SESSION_SWITCHES_PER_DAY=cap, SESSION_GAMING=gaming)
    http = SimpleNamespace(_HTTPClient__asession=object(), proxy=None, proxy_auth=None, headers=None)
    client = SimpleNamespace(http=http, ws=FakeWS(), sessions=())
    state = SimpleNamespace(channel_locks={}, her_spoke={})
    routine = SimpleNamespace(spell=lambda: spell)
    return SimpleNamespace(cfg=cfg, client=client, state=state, routine=routine)


def spell(level):
    now = datetime(2026, 1, 1, 12)
    return Spell(now, now, level, "something")


@pytest.mark.parametrize(
    ("mode", "home", "level", "kind"),
    [
        ("web", "pc", BUSY, "web"),
        ("phone", "pc", None, "phone"),
        ("pc", "pc", BUSY, "pc"),
        ("auto", "pc", BUSY, "phone"),
        ("auto", "pc", GAMING, "pc"),
        ("auto", "web", GAMING, "web"),
        ("auto", "web", None, "web"),
        ("nonsense", "pc", None, "web"),
        ("xbox", "pc", None, "xbox"),
        ("mac", "pc", None, "mac"),
        ("linux", "pc", None, "linux"),
        ("iPhone", "pc", None, "phone"),
        ("console", "pc", None, "xbox"),
        ("windows", "pc", None, "pc"),
        ("auto", "mac", None, "mac"),
    ],
)
def test_which_app_she_wants(mode, home, level, kind):
    d = dev.Device(app_with(mode, home, spell(level) if level else None))
    assert d.wanted() == kind


def test_asleep_she_keeps_whatever_she_had():
    d = dev.Device(app_with("auto", "pc", None))
    d.kind = "phone"
    d.app.routine.spell = lambda: spell(ASLEEP)
    assert d.wanted() == "phone"


async def test_each_app_gets_its_own_headers(api):
    phone = await dev.headers_for("phone", object())
    pc = await dev.headers_for("pc", object())
    web = await dev.headers_for("web", object())
    assert phone.platform == "iOS" and phone.super_properties["browser"] == "Discord iOS"
    assert phone.client_hints["Sec-CH-UA-Mobile"] == "?1"
    assert phone.encoded_super_properties == "encoded-ios"
    assert pc.super_properties["browser"] == "Discord Client" and web.super_properties["browser"] == "Chrome"
    assert api == ["ios", "windows", "web"]


async def test_a_switch_waits_until_it_has_wanted_it_for_a_while(api):
    d = dev.Device(app_with("auto", "pc", None))
    assert d.kind == "pc"
    d.app.routine.spell = lambda: spell(BUSY)
    assert await d.check(now=0) is False
    assert await d.check(now=dev.STEADY_SEC / 2) is False
    assert await d.check(now=dev.STEADY_SEC + 1) is True
    assert d.kind == "phone" and d.app.client.http.headers.platform == "iOS"
    assert d.app.client.ws.closed_with == 4000
    assert getattr(d.app.client, dev.FRESH_FLAG) is True


async def test_a_short_errand_that_ends_before_the_wait_never_switches(api):
    d = dev.Device(app_with("auto", "pc", None))
    d.app.routine.spell = lambda: spell(BUSY)
    await d.check(now=0)
    d.app.routine.spell = lambda: None
    assert await d.check(now=dev.STEADY_SEC + 1) is False and d.pending is None and d.kind == "pc"


async def test_not_while_she_is_chatting(api):
    d = dev.Device(app_with("auto", "pc", None))
    d.app.routine.spell = lambda: spell(BUSY)
    d.app.state.her_spoke = {1: ("channel", time.time())}
    await d.check(now=0)
    assert await d.check(now=dev.STEADY_SEC + 1) is False and d.kind == "pc"
    lock = asyncio.Lock()
    await lock.acquire()
    d.app.state.her_spoke = {}
    d.app.state.channel_locks = {5: lock}
    assert await d.check(now=dev.STEADY_SEC + 2) is False


async def test_only_so_many_switches_a_day(api):
    d = dev.Device(app_with("auto", "pc", None, cap=1))
    d.switches = [time.time() - 60]
    d.app.routine.spell = lambda: spell(BUSY)
    await d.check(now=0)
    assert await d.check(now=dev.STEADY_SEC + 1) is False
    d.switches = [time.time() - dev.DAY_SEC - 1]
    assert await d.check(now=dev.STEADY_SEC + 2) is True


async def test_if_the_app_details_cant_be_had_she_stays_as_she_is(api, monkeypatch):
    monkeypatch.setitem(dev.CLIENTS, "phone", ("android", "Android"))
    d = dev.Device(app_with("auto", "pc", None))
    assert await d.switch("phone") is False
    assert d.kind == "pc" and d.app.client.ws.closed_with is None


async def test_a_switch_makes_the_next_connect_identify_fresh(monkeypatch):
    seen = []

    async def original(client, **kwargs):
        seen.append(kwargs)
        return "ws"

    monkeypatch.setitem(dev._state, "from_client", original)
    client = SimpleNamespace()
    setattr(client, dev.FRESH_FLAG, True)
    await dev._from_client(None, client, resume=True, session="abc", sequence=12)
    await dev._from_client(None, client, resume=True, session="abc", sequence=12)
    assert seen[0] == {"resume": False, "session": None, "sequence": None}
    assert seen[1] == {"resume": True, "session": "abc", "sequence": 12}


async def test_at_login_she_connects_as_the_app_she_wants(api, monkeypatch):
    d = dev.Device(app_with("phone", "pc", None))
    monkeypatch.setitem(dev._state, "device", d)
    built = await dev._default_headers(None, object())
    assert built.platform == "iOS"


def test_while_gaming_she_can_be_on_her_console():
    d = dev.Device(app_with("auto", "pc", spell(GAMING), gaming="xbox"))
    assert d.wanted() == "xbox"
    d.app.cfg.SESSION_GAMING = ""
    assert d.wanted() == "pc"


async def test_every_app_has_matching_headers(api):
    mac = await dev.headers_for("mac", object())
    linux = await dev.headers_for("linux", object())
    xbox = await dev.headers_for("xbox", object())
    assert mac.platform == "macOS" and linux.platform == "Linux"
    assert xbox.super_properties["browser"] == "Discord Embedded" and xbox.client_hints["Sec-CH-UA-Mobile"] == "?0"
    assert api == ["mac", "linux", "embedded"]


def session(sid, client="web", os_name="windows", status="idle"):
    return SimpleNamespace(session_id=sid, client=client, os=SimpleNamespace(name=os_name), status=status, active=True)


def test_other_sessions_on_her_account_are_listed_but_hers_and_all_are_not():
    d = dev.Device(app_with("phone"))
    d.app.client.ws.session_id = "mine"
    d.app.client.sessions = (session("all"), session("mine", "mobile", "ios"), session("old", "web", "windows"))
    assert [s.session_id for s in d.others()] == ["old"]
    lines = d.lines()
    assert "**phone**" in lines[0] and any("web on windows (idle)" in ln for ln in lines)
    d.app.client.sessions = (session("all"), session("mine", "mobile", "ios"))
    assert d.others() == [] and "no other sessions" in d.lines()[-1]


def test_the_log_says_when_another_session_opens_but_not_for_her_own(caplog):
    d = dev.Device(app_with("phone"))
    d.app.client.ws.session_id = "mine"
    with caplog.at_level("INFO"):
        d.saw(session("mine", "mobile", "ios"), "opened")
        d.saw(session("all"), "opened")
        d.saw(session("other", "web", "windows"), "opened")
    said = [r.getMessage() for r in caplog.records if "another session" in r.getMessage()]
    assert said == ["another session on her account opened: web on windows (idle)"]
