import asyncio
import time

from discord import utils as discord_utils
from discord.gateway import DiscordWebSocket

from mitski.core import logs
from mitski.core.component import Component
from mitski.social.routine import BUSY, GAMING

log = logs.get("device")

CLIENTS = {
    "web": ("web", "Windows"),
    "pc": ("windows", "Windows"),
    "mac": ("mac", "macOS"),
    "linux": ("linux", "Linux"),
    "phone": ("ios", "iOS"),
    "xbox": ("embedded", "Windows"),
}
ALIASES = {
    "browser": "web",
    "windows": "pc",
    "desktop": "pc",
    "macos": "mac",
    "iphone": "phone",
    "ios": "phone",
    "mobile": "phone",
    "console": "xbox",
}
MODES = (*CLIENTS, "auto")
HOMES = ("pc", "web", "mac", "linux")
GAMING_APPS = (*HOMES, "xbox")
CHECK_SEC = 300
STEADY_SEC = 20 * 60
QUIET_SEC = 180
DAY_SEC = 86400
FETCH_TIMEOUT = 5
FRESH_FLAG = "_mitski_fresh_identify"
NOT_A_DEVICE = "all"

_state = {"device": None, "default": None, "from_client": None}


def pick(value, allowed, fallback):
    value = str(value or "").strip().lower()
    value = ALIASES.get(value, value)
    return value if value in allowed else fallback


async def headers_for(kind, session, proxy=None, proxy_auth=None):
    found = CLIENTS.get(kind)
    if found is None:
        return None
    client, platform = found
    try:
        props, extra, encoded = await asyncio.wait_for(
            discord_utils.Headers.get_api_properties(session, client, proxy=proxy, proxy_auth=proxy_auth),
            timeout=FETCH_TIMEOUT,
        )
    except Exception as e:
        log.warning("couldn't get the %s client's details (%r), keeping what she has", kind, e)
        return None
    version = str(props.get("browser_version") or "").split(".")[0]
    major = int(version) if version.isdigit() else discord_utils.Headers.FALLBACK_BROWSER_VERSION
    return discord_utils.Headers(
        platform=platform,
        major_version=major,
        super_properties=props,
        encoded_super_properties=encoded,
        extra_gateway_properties=extra,
    )


async def _default_headers(cls, session, proxy=None, proxy_auth=None):
    device = _state["device"]
    built = await headers_for(device.kind, session, proxy, proxy_auth) if device is not None else None
    if built is not None:
        log.info("her session is the %s client (%s)", device.kind, built.super_properties.get("os"))
        return built
    return await _state["default"](session, proxy, proxy_auth)


async def _from_client(cls, client, **kwargs):
    if getattr(client, FRESH_FLAG, False):
        setattr(client, FRESH_FLAG, False)
        kwargs.update(resume=False, session=None, sequence=None)
    return await _state["from_client"](client, **kwargs)


def install(device):
    _state["device"] = device
    if _state["default"] is None:
        _state["default"] = discord_utils.Headers.default
        _state["from_client"] = DiscordWebSocket.from_client
        discord_utils.Headers.default = classmethod(_default_headers)
        DiscordWebSocket.from_client = classmethod(_from_client)


def describe(session):
    os_name = getattr(getattr(session, "os", None), "name", None) or str(getattr(session, "os", "?"))
    return f"{session.client} on {os_name} ({session.status})"


class Device(Component):
    def __init__(self, app):
        super().__init__(app)
        self.kind = self.wanted(at_start=True)
        self.pending = None
        self.switches = []
        install(self)

    @property
    def mode(self):
        return pick(self.cfg.SESSION_CLIENT, MODES, "web")

    @property
    def home(self):
        return pick(self.cfg.SESSION_HOME, HOMES, "pc")

    @property
    def gaming(self):
        return pick(self.cfg.SESSION_GAMING, GAMING_APPS, self.home)

    def wanted(self, at_start=False):
        if self.mode != "auto":
            return self.mode
        try:
            spell = self.app.routine.spell()
        except Exception:
            spell = None
        if spell is None:
            return self.home
        if spell.level == GAMING:
            return self.gaming
        if spell.level == BUSY:
            return "phone"
        return self.home if at_start else self.kind

    def own_session(self):
        return getattr(getattr(self.app.client, "ws", None), "session_id", None)

    def others(self):
        own = self.own_session()
        sessions = getattr(self.app.client, "sessions", None) or ()
        return [s for s in sessions if s.session_id not in (NOT_A_DEVICE, own)]

    def lines(self):
        out = [f"her session: the **{self.kind}** client (SESSION_CLIENT: {self.mode})"]
        others = self.others()
        if not others:
            return [*out, "no other sessions on her account, only hers shows by her name"]
        out.append(f"{len(others)} other session(s) on her account, these show by her name too:")
        out += [f"- {describe(s)}" for s in others]
        out.append(
            "they're not this bot: a browser or app logged in as her, the wordle browser mid-game, or an old copy of "
            "the bot still running. close them where they're open"
        )
        return out

    def report(self):
        others = self.others()
        if not others:
            log.info("her session is the %s client, the only one on her account", self.kind)
            return
        log.warning(
            "her session is the %s client, but her account has %d other session(s) open that show by her name too: "
            "%s. they're not this bot (a browser or app logged in as her, or an old copy of the bot still running)",
            self.kind,
            len(others),
            ", ".join(describe(s) for s in others),
        )

    def saw(self, session, what):
        if session.session_id in (NOT_A_DEVICE, self.own_session()):
            return
        log.info("another session on her account %s: %s", what, describe(session))

    def switched_lately(self, now=None):
        now = time.time() if now is None else now
        self.switches = [t for t in self.switches if now - t < DAY_SEC]
        return len(self.switches)

    def chatting(self, now=None):
        now = time.time() if now is None else now
        if any(lock.locked() for lock in self.state.channel_locks.values()):
            return True
        return any(now - when < QUIET_SEC for _channel, when in self.state.her_spoke.values())

    async def run(self):
        while True:
            await asyncio.sleep(CHECK_SEC)
            try:
                await self.check()
            except Exception:
                log.warning("checking her session failed", exc_info=True)

    async def check(self, now=None):
        clock = time.monotonic() if now is None else now
        want = self.wanted()
        if want == self.kind:
            self.pending = None
            return False
        if self.pending is None or self.pending[0] != want:
            self.pending = (want, clock)
            return False
        if clock - self.pending[1] < STEADY_SEC:
            return False
        if self.switched_lately() >= int(self.cfg.SESSION_SWITCHES_PER_DAY):
            return False
        if self.chatting():
            return False
        return await self.switch(want)

    async def switch(self, kind):
        client = self.app.client
        http = client.http
        session = getattr(http, "_HTTPClient__asession", None)
        if not session:
            return False
        headers = await headers_for(kind, session, getattr(http, "proxy", None), getattr(http, "proxy_auth", None))
        if headers is None:
            return False
        old, self.kind, self.pending = self.kind, kind, None
        http.headers = headers
        self.switches.append(time.time())
        log.info("her session goes from the %s client to the %s client", old, kind)
        setattr(client, FRESH_FLAG, True)
        ws = getattr(client, "ws", None)
        if ws is not None:
            await ws.close(code=4000)
        return True
