import asyncio
import itertools
import json
import logging
import re
import time
from pathlib import Path
from types import SimpleNamespace

import discord
from aiohttp import web

from mitski.admin.registry import GROUPS, help_text, parse
from mitski.config.schema import ID_LISTS, NEEDS_RELOAD, OPTIONS, SECTIONS
from mitski.config.settings import LIVE_LISTS, coerce, is_range, prefix_problem
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.metrics import _pct
from mitski.dashboard import maps, views
from mitski.dashboard.activity import LogTap
from mitski.dashboard.auth import PIN_MIN, SESSION_DAYS, Auth, pin_problem
from mitski.dashboard.discord_ops import Captchas, Ops
from mitski.dashboard.gate import Gate

log = logs.get("dashboard")

STATIC = Path(__file__).resolve().parent / "static"
STATIC_LINK = re.compile(r'\b(src|href)="/static/([\w.-]+)"')
COOKIE = "mitski_dashboard"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
ANY_HOST = {"0.0.0.0", "::", ""}
NOT_HERE = {"mute", "unmute", "printchat"}
WITH_IDS = {"mute", "unmute"}
LOG_LINES = 400
PEOPLE_MAX = 500
GRAPH_CACHE_SEC = 60
MAPS = {"social": maps.social_web, "countries": maps.countries_map, "interests": maps.interests_map}
MOOD_EVERY_SEC = 600
PEOPLE_SORTS = {"name", "talks", "facts", "like", "trust", "hurt", "last_seen"}
STREAM_PING_SEC = 20
OPEN = {"/", "/api/auth/state", "/api/auth/setup", "/api/auth/login"}
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


async def _wrap(key, call):
    return {key: await call}


def versioned(page):
    def stamp(m):
        name = m.group(2)
        try:
            version = int((STATIC / name).stat().st_mtime)
        except OSError:
            return m.group(0)
        return f'{m.group(1)}="/static/{name}?v={version}"'

    return STATIC_LINK.sub(stamp, page.read_text(encoding="utf-8"))


class WebChannel:
    _ids = itertools.count(1)

    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.out = []
        self.answered = False
        self.id = 0
        self.guild = None
        self.name = "dashboard"

    async def send(self, content=None, **kwargs):
        texts = [content] if content else []
        files = [kwargs.get("file"), *(kwargs.get("files") or [])]
        texts += [f"[file: {getattr(f, 'filename', 'file')}]" for f in files if f is not None]
        for text in texts:
            if self.answered:
                self.dashboard.tap.publish({"type": "reply", "t": time.time(), "text": text})
            else:
                self.out.append(text)
        return SimpleNamespace(id=next(self._ids))

    def typing(self):
        return _NoTyping()


class _NoTyping:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _kind(option):
    default = option.default
    if option.key in ID_LISTS:
        return "list"
    if option.choices:
        return "choice"
    if isinstance(default, bool):
        return "bool"
    if isinstance(default, int):
        return "int"
    if isinstance(default, float):
        return "float"
    if is_range(default):
        return "range"
    if isinstance(default, list):
        return "list"
    return "text"


class Dashboard(Component):
    def __init__(self, app):
        super().__init__(app)
        self.tap = LogTap()
        self.saving = asyncio.Lock()
        self.runner = None
        self.auth = None
        self.url = ""
        self.moodlog = views.MoodLog()
        self._graph_cache = None
        self._map_cache = {}
        self.ops = Ops(app)
        self.captchas = Captchas(self)
        self.gate = Gate(app, self)

    @property
    def on(self):
        return bool(self.cfg.DASHBOARD)

    async def start(self):
        if not self.on or self.runner is not None:
            return
        self.tap.loop = asyncio.get_running_loop()
        for name in (logs.ROOT, "discord"):
            logger = logging.getLogger(name)
            if self.tap not in logger.handlers:
                logger.addHandler(self.tap)
        self.auth = Auth(self.cfg.paths.data_file("dashboard.json"))
        app = web.Application(middlewares=[self._guard], client_max_size=1024**2)
        app.add_routes(
            [
                web.get("/", self._index),
                web.get("/api/auth/state", self._auth_state),
                web.post("/api/auth/setup", self._setup),
                web.post("/api/auth/login", self._login),
                web.post("/api/auth/logout", self._logout),
                web.post("/api/auth/pin", self._change_pin),
                web.static("/static", STATIC),
                web.get("/api/summary", self._summary),
                web.get("/api/timeline", self._timeline),
                web.get("/api/stats", self._stats),
                web.get("/api/config", self._config),
                web.post("/api/config", self._save_config),
                web.post("/api/command", self._command),
                web.get("/api/help", self._help),
                web.get("/api/people", self._people),
                web.get("/api/person/{uid}", self._person),
                web.get("/api/servers", self._servers),
                web.get("/api/queue", self._queue),
                web.get("/api/logs", self._logs),
                web.get("/api/stream", self._stream),
                web.get("/api/memory/her", self._her_memory),
                web.get("/api/memory/{uid}", self._memory),
                web.get("/api/graph", self._graph),
                web.get("/api/graph/{kind}", self._map),
                web.get("/api/words", self._words),
                web.get("/api/wordtree", self._wordtree),
                web.get("/api/chats", self._chats),
                web.get("/api/heatmap", self._heatmap),
                web.get("/api/daily", self._daily),
                web.get("/api/her", self._her),
                web.get("/api/channels", self._channels),
                web.get("/api/people/options", self._people_options),
                web.get("/api/emoji", self._emoji),
                web.get("/api/health", self._health),
                web.post("/api/save", self._save_now),
                web.post("/api/backup", self._backup),
                web.get("/api/invite", self._invite),
                web.post("/api/servers/join", self._join),
                web.get("/api/servers/{gid}/steps", self._steps),
                web.post("/api/servers/{gid}/verify", self._verify),
                web.post("/api/servers/{gid}/onboard", self._onboard),
                web.post("/api/servers/{gid}/leave", self._leave),
                web.get("/api/captchas", self._captchas),
                web.post("/api/captchas/{cid}", self._captcha_answer),
                web.get("/api/dms", self._dms),
                web.get("/api/dms/user/{uid}", self._dm_with),
                web.get("/api/dms/{cid}", self._dm_history),
                web.post("/api/dms/send", self._dm_send),
                web.get("/api/browse", self._browse),
                web.get("/api/browse/{cid}", self._browse_history),
                web.post("/api/browse/send", self._browse_send),
                web.get("/api/friends", self._friends),
                web.post("/api/friends/{uid}", self._friend_action),
                web.get("/api/gate/{gid}", self._gate),
                web.post("/api/gate/use", self._gate_use),
                web.post("/api/gate/react", self._gate_react),
                web.get("/api/gate/commands/{cid}", self._gate_commands),
                web.post("/api/gate/command", self._gate_command),
                web.post("/api/gate/send", self._gate_send),
                web.post("/api/modals/{mid}", self._modal_submit),
                web.post("/api/modals/{mid}/dismiss", self._modal_dismiss),
            ]
        )
        host, port = str(self.cfg.DASHBOARD_HOST or "127.0.0.1"), int(self.cfg.DASHBOARD_PORT)
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        try:
            await web.TCPSite(self.runner, host, port).start()
        except OSError as e:
            log.error("the dashboard couldn't start on %s:%d (%s), is something else using that port?", host, port, e)
            await self.runner.cleanup()
            self.runner = None
            return
        shown = "127.0.0.1" if host in ANY_HOST else host
        self.url = f"http://{shown}:{port}/"
        log.info("dashboard: %s%s", self.url, "" if self.auth.pin_set else " (open it on this pc to choose its PIN)")
        self.app.tasks.spawn(self._sample_mood(), name="dashboard-mood")
        self.app.client.captcha_handler = self.captchas.solve
        self.gate.install()

    async def stop(self):
        self.gate.uninstall()
        for name in (logs.ROOT, "discord"):
            logging.getLogger(name).removeHandler(self.tap)
        if self.runner is not None:
            await self.runner.cleanup()
            self.runner = None

    def _host_ok(self, request):
        raw = (request.host or "").lower()
        if raw.startswith("["):
            host = raw[1:].split("]", 1)[0]
        else:
            host = raw.rsplit(":", 1)[0] if raw.count(":") == 1 else raw
        allowed = str(self.cfg.DASHBOARD_HOST or "").lower()
        return allowed in ANY_HOST or host in LOCAL_HOSTS or host == allowed

    def _logged_in(self, request):
        return self.auth is not None and self.auth.valid(request.cookies.get(COOKIE))

    @staticmethod
    def _from_this_pc(request):
        return (request.remote or "") in LOOPBACK

    @web.middleware
    async def _guard(self, request, handler):
        if not self._host_ok(request):
            return web.Response(status=403, text="this dashboard only answers on its own address")
        if request.method == "POST" and request.headers.get("X-Mitski") != "1":
            return web.json_response({"error": "missing header"}, status=403)
        if request.path.startswith("/static/"):
            response = await handler(request)
            response.headers["Cache-Control"] = "no-cache"
            return response
        if request.path in OPEN or self._logged_in(request):
            return await handler(request)
        return web.json_response({"error": "not logged in"}, status=401)

    def _start_session(self, response):
        response.set_cookie(
            COOKIE, self.auth.new_session(), max_age=SESSION_DAYS * 86400, httponly=True, samesite="Strict", path="/"
        )
        return response

    async def _auth_state(self, request):
        return web.json_response(
            {
                "pin_set": self.auth.pin_set,
                "can_set": self._from_this_pc(request),
                "logged_in": self._logged_in(request),
                "pin_min": PIN_MIN,
            }
        )

    async def _setup(self, request):
        if self.auth.pin_set:
            return web.json_response({"error": "a PIN is already set"}, status=409)
        if not self._from_this_pc(request):
            return web.json_response({"error": "the first PIN can only be set on the pc she runs on"}, status=403)
        body = await request.json()
        pin = str(body.get("pin") or "")
        problem = pin_problem(pin)
        if problem:
            return web.json_response({"error": problem}, status=400)
        await asyncio.to_thread(self.auth.set_pin, pin)
        log.info("dashboard: PIN set")
        return self._start_session(web.json_response({"ok": True}))

    async def _login(self, request):
        who = request.remote or "?"
        wait = self.auth.wait_for(who)
        if wait:
            return web.json_response({"error": f"too many wrong tries, wait {wait}s"}, status=429)
        body = await request.json()
        if not await asyncio.to_thread(self.auth.check_pin, str(body.get("pin") or "")):
            self.auth.missed(who)
            log.warning("dashboard: wrong PIN from %s", who)
            return web.json_response({"error": "wrong PIN"}, status=401)
        self.auth.got_in(who)
        return self._start_session(web.json_response({"ok": True}))

    async def _logout(self, request):
        self.auth.end(request.cookies.get(COOKIE))
        response = web.json_response({"ok": True})
        response.del_cookie(COOKIE, path="/")
        return response

    async def _change_pin(self, request):
        body = await request.json()
        who = request.remote or "?"
        wait = self.auth.wait_for(who)
        if wait:
            return web.json_response({"error": f"too many wrong tries, wait {wait}s"}, status=429)
        if not await asyncio.to_thread(self.auth.check_pin, str(body.get("current") or "")):
            self.auth.missed(who)
            return web.json_response({"error": "the current PIN is wrong"}, status=401)
        new = str(body.get("pin") or "")
        problem = pin_problem(new)
        if problem:
            return web.json_response({"error": problem}, status=400)
        await asyncio.to_thread(self.auth.set_pin, new)
        log.info("dashboard: PIN changed, every other browser is logged out")
        return self._start_session(web.json_response({"ok": True}))

    async def _index(self, request):
        page = "index.html" if self._logged_in(request) else "login.html"
        html = await asyncio.to_thread(versioned, STATIC / page)
        return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def _summary(self, request):
        app, cfg = self.app, self.cfg
        me = getattr(app.client, "user", None)
        done = list(app.metrics.done)
        sent = sorted(t.to_first_send for t in done if t.to_first_send is not None)
        use = app.llm.gpu_use
        up = max(1.0, time.monotonic() - app.up_since)
        busy = sum(j["run"] for j in use.jobs.values())
        cache = app.llm.cache_stats
        spell = app.routine.spell() if app.routine.on else None
        maintenance = app.maintenance
        drift = (app.drift.data.get("checks") or [])[-1:] if app.drift.on else []
        info = app.llm.info
        return web.json_response(
            {
                "name": getattr(me, "display_name", None) or getattr(me, "name", "mitski"),
                "online": me is not None and not app.stopping,
                "stopping": app.stopping,
                "up": up,
                "servers": len(app.guilds),
                "people": len(app.memory.people),
                "replies": len(sent),
                "dropped": len(done) - len(sent),
                "p50": _pct(sent, 50) if sent else None,
                "p95": _pct(sent, 95) if sent else None,
                "messages_24h": app.activity.total("messages"),
                "replies_24h": app.activity.total("replies"),
                "gpu_busy": busy / up,
                "cache": cache["cached"] / max(1, cache["prompt"] + cache["cached"]) if cache["calls"] else None,
                "doing": (spell.what if spell else "free") if app.routine.on else "routine off",
                "level": getattr(spell, "level", None) or "free",
                "mood": app.feelings.mood_words() or "nothing much",
                "body": app.body.feeling(private=True) if app.body.on else "",
                "session": maintenance.report() if maintenance.running else "",
                "paused": maintenance.paused,
                "downtime": len(app.downtime.waiting),
                "drift": drift[0]["overall"] if drift else None,
                "tasks": len(app.tasks),
                "model": {
                    "api": cfg.LLM_API,
                    "url": cfg.llm_url,
                    "format": app.llm.fmt.label,
                    "name": info.model,
                    "slots": info.slots,
                    "ctx": info.n_ctx,
                    "loras": len(info.lora),
                    "turn_lora": bool(info.turns),
                },
                "prefix": cfg.COMMAND_PREFIX,
            }
        )

    async def _timeline(self, request):
        return web.json_response({"bucket": 600, "rows": self.app.activity.series(("messages", "replies", "gpu"))})

    async def _stats(self, request):
        use = self.app.llm.gpu_use
        jobs = [
            {
                "job": name,
                "calls": j["calls"],
                "wait": j["wait"] / max(1, j["calls"]),
                "max_wait": j["max_wait"],
                "run": j["run"] / max(1, j["calls"]),
                "total": j["run"],
                "tokens_in": j["new"] // max(1, j["calls"]),
                "tokens_out": j["out"] // max(1, j["calls"]),
                "background": j["background"],
                "dropped": j.get("dropped", 0),
            }
            for name, j in sorted(use.jobs.items(), key=lambda kv: -kv[1]["run"])
        ]
        lines = await self.app.admin._stats(None)
        return web.json_response({"lines": lines, "jobs": jobs})

    async def _logs(self, request):
        return web.json_response({"lines": list(self.tap.lines)[-LOG_LINES:]})

    async def _stream(self, request):
        response = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )
        await response.prepare(request)
        queue = asyncio.Queue()
        self.tap.listeners.add(queue)
        try:
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), STREAM_PING_SEC)
                    await response.write(f"data: {json.dumps(item, ensure_ascii=False)}\n\n".encode())
                except TimeoutError:
                    await response.write(b": ping\n\n")
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            self.tap.listeners.discard(queue)
        return response

    async def _people(self, request):
        app, q = self.app, request.query.get("q", "").strip().lower()
        feelings, blocked = app.feelings, app.blocking.blocked
        rows = []
        for uid, d in list(app.memory.people.items()):
            name = str(d.get("name") or "")
            if q and q not in name.lower() and q not in str(d.get("username") or "").lower() and q != uid:
                continue
            view = feelings.view(d) if feelings.people_on else {}
            rows.append(
                {
                    "id": uid,
                    "name": name,
                    "username": d.get("username") or "",
                    "talks": d.get("talks", 0),
                    "last_seen": d.get("last_seen") or 0,
                    "facts": len(d.get("facts") or []),
                    "like": round(view.get("like", 0)),
                    "trust": round(view.get("trust", 0)),
                    "hurt": round(view.get("hurt", 0)),
                    "blocked": int(uid) in blocked,
                    "ignored": int(uid) in self.cfg.ignored,
                }
            )
        key = request.query.get("sort", "last_seen")
        key = key if key in PEOPLE_SORTS else "last_seen"
        rows.sort(key=lambda r: r["name"].lower())
        if key == "name":
            rows.sort(key=lambda r: r["name"].lower(), reverse=request.query.get("dir") == "desc")
        else:
            rows.sort(key=lambda r: r[key], reverse=request.query.get("dir", "desc") != "asc")
        return web.json_response({"people": rows[:PEOPLE_MAX], "total": len(rows)})

    async def _person(self, request):
        uid = request.match_info["uid"]
        memory = await self.run(f"mem {uid}")
        feel = await self.run(f"feel {uid}") if self.app.feelings.people_on else []
        return web.json_response({"memory": "\n".join(memory), "feelings": "\n".join(feel)})

    async def _servers(self, request):
        app, cfg = self.app, self.cfg
        rows = []
        for g in sorted(app.guilds, key=lambda g: g.name.lower()):
            channels = [{"id": c.id, "name": c.name} for c in getattr(g, "text_channels", []) if c.id in cfg.channels]
            rows.append({"id": str(g.id), "name": g.name, "channels": channels, **self.ops.server_settings(g)})
        return web.json_response({"servers": rows, "pace": self.ops.pace_limits()})

    async def _queue(self, request):
        return web.json_response({"waiting": views.waiting(self.app)})

    @staticmethod
    def _days(request, default):
        try:
            return max(1, min(365, int(request.query.get("days", default))))
        except ValueError:
            return default

    @staticmethod
    def _who(request):
        who = request.query.get("who", "her").strip()
        return who if who in ("her", "all", "") or who.isdigit() else "her"

    async def _memory(self, request):
        uid = request.match_info["uid"]
        if not uid.isdigit():
            return web.json_response({"error": "not a user id"}, status=400)
        found = views.person_memory(self.app, uid)
        if found is None:
            return web.json_response({"error": "she doesn't remember anyone with that id"}, status=404)
        return web.json_response(found)

    async def _her_memory(self, request):
        return web.json_response(views.her_memory(self.app))

    async def _graph(self, request):
        now = time.monotonic()
        if self._graph_cache is None or now - self._graph_cache[0] > GRAPH_CACHE_SEC:
            self._graph_cache = (now, views.graph(self.app))
        return web.json_response(self._graph_cache[1])

    async def _map(self, request):
        build = MAPS.get(request.match_info["kind"])
        if build is None:
            return web.json_response({"error": "no map like that"}, status=404)
        kind, now = request.match_info["kind"], time.monotonic()
        cached = self._map_cache.get(kind)
        if cached is None or now - cached[0] > GRAPH_CACHE_SEC:
            cached = self._map_cache[kind] = (now, build(self.app))
        return web.json_response(cached[1])

    async def _words(self, request):
        return web.json_response(views.word_cloud(self.app, self._who(request), self._days(request, 30)))

    async def _wordtree(self, request):
        root = request.query.get("root", "")
        after = request.query.get("dir", "after") != "before"
        tree = views.word_tree(self.app, root, self._who(request), self._days(request, 30), after)
        return web.json_response(tree)

    async def _chats(self, request):
        who = request.query.get("who", "").strip()
        who = who if who == "her" or who.isdigit() else ""
        found = views.search_chats(self.app, request.query.get("q", "").strip(), who, self._days(request, 90))
        return web.json_response({"messages": found})

    async def _heatmap(self, request):
        who = request.query.get("who", "").strip()
        who = who if who == "her" or who.isdigit() else ""
        return web.json_response(views.heatmap(self.app, who, self._days(request, 30)))

    async def _daily(self, request):
        return web.json_response({"days": views.counts_by_day(self.app, self._days(request, 14))})

    async def _her(self, request):
        return web.json_response(views.her_day(self.app, self.moodlog))

    async def _channels(self, request):
        return web.json_response({"servers": views.channels(self.app)})

    async def _people_options(self, request):
        return web.json_response({"people": views.people_options(self.app)})

    async def _emoji(self, request):
        return web.json_response({"emoji": views.emoji_counts(self.app, self._who(request), self._days(request, 30))})

    async def _health(self, request):
        found = await views.health(self.app)
        lines = list(self.tap.lines)
        found["problems"] = [ln for ln in lines if ln["level"] in ("WARNING", "ERROR", "CRITICAL")][-40:]
        found["last_save"] = getattr(self.app, "saved_at", None)
        return web.json_response(found)

    async def _save_now(self, request):
        await self.app.save()
        log.info("saved from the dashboard")
        return web.json_response({"ok": True})

    async def _backup(self, request):
        await self.app.save()
        made = await asyncio.to_thread(views.backup, self.app)
        log.info("backup made from the dashboard: %s", made["name"])
        return web.json_response(made)

    async def _discord(self, call):
        try:
            return web.json_response(await call)
        except discord.HTTPException as e:
            return web.json_response({"error": f"discord said {e.status}: {e.text or e}"}, status=400)
        except (ValueError, discord.ClientException) as e:
            return web.json_response({"error": str(e)}, status=400)

    async def _invite(self, request):
        return await self._discord(self.ops.preview(request.query.get("url", "").strip()))

    async def _join(self, request):
        body = await request.json()

        async def joining():
            joined = await self.ops.join(str(body.get("url") or "").strip())
            if joined.get("guild"):
                self.gate.watch(joined["guild"]["id"])
            return joined

        return await self._discord(joining())

    async def _gate(self, request):
        return await self._discord(self.gate.overview(request.match_info["gid"]))

    async def _gate_use(self, request):
        body = await request.json()
        return await self._discord(self.gate.use(body.get("message"), body.get("custom_id"), body.get("values")))

    async def _gate_react(self, request):
        body = await request.json()
        call = self.gate.react(body.get("message"), str(body.get("name") or ""), body.get("id"), bool(body.get("on")))
        return await self._discord(call)

    async def _gate_commands(self, request):
        return await self._discord(_wrap("commands", self.gate.slash(request.match_info["cid"])))

    async def _gate_command(self, request):
        body = await request.json()
        call = self.gate.run(body.get("channel"), str(body.get("path") or ""), body.get("options") or {})
        return await self._discord(call)

    async def _gate_send(self, request):
        body = await request.json()

        async def sending():
            ch = await self.gate._channel(body.get("channel"))
            if getattr(ch, "guild", None) is None:
                raise ValueError("that's not a server channel")
            self.gate.watch(ch.guild.id)
            return await self.ops.send(body.get("text"), ch.id)

        return await self._discord(sending())

    async def _modal_submit(self, request):
        body = await request.json()
        return await self._discord(self.gate.submit(request.match_info["mid"], body.get("values") or {}))

    async def _modal_dismiss(self, request):
        return web.json_response(self.gate.dismiss(request.match_info["mid"]))

    async def _steps(self, request):
        return await self._discord(self.ops.steps(request.match_info["gid"]))

    async def _verify(self, request):
        body = await request.json()
        call = self.ops.verify(
            request.match_info["gid"], body.get("version"), body.get("fields") or [], body.get("answers") or {}
        )
        return await self._discord(call)

    async def _onboard(self, request):
        body = await request.json()
        call = self.ops.onboard(
            request.match_info["gid"],
            body.get("options") or [],
            body.get("prompts_seen") or body.get("prompts") or [],
            body.get("options_seen"),
            bool(body.get("first")),
        )
        return await self._discord(call)

    async def _leave(self, request):
        return await self._discord(self.ops.leave(request.match_info["gid"]))

    async def _captchas(self, request):
        return web.json_response({"captchas": self.captchas.listing()})

    async def _captcha_answer(self, request):
        body = await request.json()
        ok = self.captchas.answer(request.match_info["cid"], body.get("token"))
        return web.json_response({"ok": ok}, status=200 if ok else 404)

    async def _dms(self, request):
        return web.json_response({"dms": self.ops.dms(), "pace": self.ops.pace_limits()})

    async def _dm_history(self, request):
        call = self.ops.history(request.match_info["cid"], request.query.get("before"), request.query.get("limit", 50))
        return await self._discord(_wrap("messages", call))

    async def _dm_with(self, request):
        async def opened():
            channel = await self.ops._channel(uid=request.match_info["uid"])
            return {"channel": str(channel.id), "messages": await self.ops.history(channel.id)}

        return await self._discord(opened())

    async def _browse(self, request):
        return web.json_response({"servers": self.ops.browse_tree(), "pace": self.ops.pace_limits()})

    async def _browse_history(self, request):
        call = self.ops.history(request.match_info["cid"], request.query.get("before"), request.query.get("limit", 50))
        return await self._discord(_wrap("messages", call))

    async def _browse_send(self, request):
        body = await request.json()
        return await self._discord(self.ops.send(body.get("text"), body.get("channel"), reply_to=body.get("reply_to")))

    async def _dm_send(self, request):
        body = await request.json()
        return await self._discord(self.ops.send(body.get("text"), body.get("channel"), body.get("user")))

    async def _friends(self, request):
        return web.json_response({"relationships": self.ops.relationships()})

    async def _friend_action(self, request):
        body = await request.json()
        call = self.ops.friend_action(request.match_info["uid"], str(body.get("action") or ""))
        return await self._discord(_wrap("result", call))

    async def _sample_mood(self):
        while True:
            try:
                self.moodlog.sample(self.app)
            except Exception:
                log.debug("sampling her mood didn't work", exc_info=True)
            await asyncio.sleep(MOOD_EVERY_SEC)

    async def _config(self, request):
        cfg = self.cfg
        sections = []
        for section in SECTIONS:
            options = []
            for o in section.options:
                value, choices = cfg.get(o.key), list(o.choices)
                if choices and isinstance(o.default, bool):
                    choices += [c for c in ("true", "false") if c not in choices]
                    value = str(value).lower() if isinstance(value, bool) else value
                options.append(
                    {
                        "key": o.key,
                        "value": value,
                        "default": o.default,
                        "doc": o.doc,
                        "kind": _kind(o),
                        "choices": choices,
                        "live_list": o.key in LIVE_LISTS or o.key in ID_LISTS,
                        "reload": o.key in NEEDS_RELOAD,
                    }
                )
            sections.append({"title": section.title, "options": options})
        return web.json_response({"sections": sections, "file": str(cfg.paths.config)})

    async def _save_config(self, request):
        body = await request.json()
        key, raw = str(body.get("key") or ""), body.get("value")
        if key not in OPTIONS:
            return web.json_response({"error": f"no option {key}"}, status=400)
        cfg = self.cfg
        if key == "COMMAND_PREFIX" and prefix_problem(str(raw or "")):
            return web.json_response({"error": prefix_problem(str(raw or ""))}, status=400)
        try:
            async with self.saving:
                if key in LIVE_LISTS:
                    before = cfg.saved_list(key)
                    values = [int(v) for v in (raw or [])]
                    await asyncio.to_thread(cfg.save_list, key, values)
                    cfg.refresh_live(key, before)
                    value = values
                else:
                    if key in ID_LISTS:
                        raw = [int(v) for v in (raw or [])]
                    value = coerce(key, raw)
                    await asyncio.to_thread(cfg.save_value, key, value)
                applies = self.app.settings_changed(key)
        except (ValueError, TypeError) as e:
            return web.json_response({"error": f"not a valid value: {e}"}, status=400)
        except Exception as e:
            log.warning("saving %s from the dashboard failed", key, exc_info=True)
            return web.json_response({"error": str(e)}, status=500)
        log.info(
            "dashboard: %s = %s%s",
            key,
            json.dumps(value, ensure_ascii=False),
            "" if applies == "now" else " (takes effect after a reload)",
        )
        if isinstance(value, bool) and OPTIONS[key].choices:
            value = str(value).lower()
        return web.json_response({"ok": True, "value": value, "applies": applies})

    async def _command(self, request):
        body = await request.json()
        text = str(body.get("text") or "").strip()
        if not text:
            return web.json_response({"out": []})
        log.info("dashboard ran: %s", text)
        return web.json_response({"out": await self.run(text)})

    async def _help(self, request):
        prefix = self.cfg.COMMAND_PREFIX
        commands = [
            {"group": title, "name": c.name, "aliases": list(c.aliases), "args": c.args, "about": c.about}
            for title, group in GROUPS
            for c in group
        ]
        return web.json_response({"prefix": prefix, "commands": commands, "text": help_text(prefix)})

    async def run(self, text):
        prefix = self.cfg.COMMAND_PREFIX
        text = text.strip()
        if not text.startswith(prefix):
            text = prefix + text
        call = parse(text, prefix)
        if call is None:
            return [f"no command like that, `{prefix}help` lists them"]
        if call.name in NOT_HERE and not (call.name in WITH_IDS and call.ids):
            return [
                f"`{prefix}{call.name}` only works in a discord channel"
                + (" (or with channel ids)" if call.name in WITH_IDS else "")
            ]
        channel = WebChannel(self)
        call.channel = channel
        try:
            await self.app.admin._run(call, channel)
        except Exception as e:
            log.warning("dashboard command %s failed", text, exc_info=True)
            channel.out.append(f"that failed: {e}")
        channel.answered = True
        return channel.out
