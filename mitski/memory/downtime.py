import asyncio
import time

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.social.routine import ASLEEP

log = logs.get("downtime")

TICK = 60


class Downtime(Component):
    def __init__(self, app):
        super().__init__(app)
        self.waiting = {}
        self.done = 0
        self.overdue = 0
        self.working = ""
        self.started = time.monotonic()
        self.specs = {}
        self.file = JsonFile(app.cfg.paths.data_file("pending.json"))
        self.restored = ""

    @property
    def on(self):
        return bool(self.cfg.DOWNTIME)

    def resting(self):
        routine = getattr(self.app, "routine", None)
        if routine is not None and routine.level == ASLEEP:
            return "asleep"
        guilds = self.app.her_guilds()
        if guilds and all(self.app.away.asleep(g.id) for g in guilds):
            return "asleep"
        quiet_for = time.monotonic() - max(self.app.gpu.last_busy, self.started)
        if quiet_for >= self.cfg.DOWNTIME_IDLE_MIN * 60:
            return "idle"
        return ""

    def later(self, key, make, what, spec=None):
        if not self.on:
            self.app.tasks.spawn(make(), name=key)
            return
        if key not in self.waiting:
            self.waiting[key] = (time.time(), make, what)
            if spec:
                self.specs[key] = spec
                self.persist()
            log.debug("saved for later: %s", what)

    def put_back(self, key, row, spec=None):
        if key in self.waiting:
            return
        self.waiting[key] = row
        if spec:
            self.specs[key] = spec
            self.persist()

    def take(self, key):
        job = self.waiting.pop(key)
        if self.specs.pop(key, None) is not None:
            self.persist()
        return job

    def persist(self):
        jobs = {
            key: {"since": self.waiting[key][0], "what": self.waiting[key][2], "spec": spec}
            for key, spec in self.specs.items()
            if key in self.waiting
        }
        memory = self.memory
        notes = {
            str(uid): channel.id
            for uid, channel in list(memory.last_channel.items())
            if channel is not None
            and (d := memory.people.get(str(uid))) is not None
            and d.get("since_notes", 0) + d.get("heard", 0) >= 1
        }
        try:
            self.file.save({"jobs": jobs, "notes": notes})
        except OSError:
            log.warning("couldn't save what's still to do", exc_info=True)

    def restore(self):
        data = self.file.load()
        jobs, notes = 0, 0
        for key, row in (data.get("jobs") or {}).items():
            spec = row.get("spec") or {}
            make = self._remake(spec)
            if make is None or key in self.waiting:
                continue
            self.waiting[key] = (float(row.get("since") or time.time()), make, str(row.get("what") or key))
            self.specs[key] = spec
            jobs += 1
        memory = self.memory
        for uid, channel_id in (data.get("notes") or {}).items():
            channel = self.app.get_channel(int(channel_id))
            guild = getattr(channel, "guild", None)
            user = self.app.get_user(int(uid)) or (guild.get_member(int(uid)) if guild is not None else None)
            if channel is None or user is None or str(uid) not in memory.people:
                continue
            memory.last_channel[user.id], memory.last_user[user.id] = channel, user
            memory.maybe_update(user, channel)
            notes += 1
        if jobs or notes:
            self.restored = f"picked up {jobs} unfinished jobs and {notes} people's unwritten notes from last time"
            log.info("%s", self.restored)
        self.persist()

    def _remake(self, spec):
        app, kind = self.app, spec.get("kind")
        if kind == "reflect":
            uid = int(spec["uid"])
            return lambda: app.memory.reflect_now(uid)
        if kind == "mind":
            app.mind.queued = True
            return lambda: app.mind.think_now()
        if kind == "look-up":
            topic, name = str(spec["topic"]), str(spec.get("name") or "")
            app.knowledge.pending.add(spec.get("key") or topic)
            return lambda: app.knowledge.learn(topic, name)
        guild = app.get_guild(int(spec.get("guild") or 0))
        if guild is None:
            return None
        if kind == "server-study":
            app.servers.studying.add(guild.id)
            return lambda: app.servers.study(guild)
        if kind == "server-notes":
            channel = app.get_channel(int(spec.get("channel") or 0))
            if channel is None:
                return None
            app.servers.running.add(guild.id)
            return lambda: app.servers.update(guild, channel)
        return None

    def _due(self):
        if not self.waiting:
            return []
        now = time.time()
        order = sorted(self.waiting, key=lambda k: self.waiting[k][0])
        late = [
            (k, "waited too long") for k in order if now - self.waiting[k][0] >= self.cfg.DOWNTIME_MAX_WAIT_H * 3600
        ]
        why = self.resting()
        rest = [(k, why) for k in order if why and all(k != key for key, _ in late)]
        return late + rest

    def workers(self):
        return max(1, int(getattr(self.app.gpu, "lanes", 1) or 1) - 1)

    async def tick(self):
        maintenance = getattr(self.app, "maintenance", None)
        if self.working or (maintenance is not None and maintenance.running) or getattr(self.app, "stopping", False):
            return
        ran = False
        while not getattr(self.app, "stopping", False):
            batch = self._due()[: self.workers()]
            if not batch:
                break
            ran = True
            await self._run_batch(batch)
        if not ran:
            await self._spare_time()

    async def _run_batch(self, batch):
        jobs = [(key, why, *self.take(key)) for key, why in batch]
        self.working = " · ".join(what for _key, _why, _since, _make, what in jobs)
        try:
            await asyncio.gather(*(self._run_one(*job) for job in jobs))
        finally:
            self.working = ""

    async def _run_one(self, key, why, since, make, what):
        self.overdue += why == "waited too long"
        log.info("%s (%s, waited %d min)", what, why, (time.time() - since) // 60)
        try:
            await make()
        except Exception:
            log.warning("%s failed", what, exc_info=True)
        finally:
            self.done += 1

    async def _spare_time(self):
        practice = getattr(self.app, "practice", None)
        if practice is None or not self.resting() or not practice.wants():
            return
        self.working = "practising on an old chat"
        try:
            await practice.practise()
        except Exception:
            log.warning("practising failed", exc_info=True)
        finally:
            self.working = ""

    async def run(self):
        while True:
            await asyncio.sleep(TICK)
            try:
                await self.tick()
            except Exception:
                log.warning("downtime check failed", exc_info=True)

    def report(self):
        if not self.on:
            return "downtime: off, memory work runs right away"
        why = self.resting()
        state = f"resting ({why})" if why else "busy"
        doing = f", doing: {self.working}" if self.working else ""
        late = f", {self.overdue} ran anyway after {self.cfg.DOWNTIME_MAX_WAIT_H}h" if self.overdue else ""
        back = f" · {self.restored}" if self.restored else ""
        return f"downtime: {state}, {len(self.waiting)} jobs waiting, {self.done} done{late}{doing}{back}"
