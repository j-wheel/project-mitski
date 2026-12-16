import asyncio
import time

from mitski.core import logs
from mitski.core.component import Component
from mitski.llm import gpu

log = logs.get("maintenance")

PAUSE_MAX_MIN = 30


class Maintenance(Component):
    def __init__(self, app):
        super().__init__(app)
        self.running = False
        self.paused = False
        self.stopping = False
        self.doing = ""
        self.started = 0.0
        self.finished = asyncio.Event()
        self.finished.set()
        self.last = ""
        self.kind = "maintenance"
        self.last_practice = ""

    @property
    def pause_min(self):
        return float(self.cfg.get("MAINTENANCE_MAX_MIN", PAUSE_MAX_MIN) or 0)

    def until(self):
        limit = self.pause_min
        return self.started + limit * 60 if limit > 0 else float("inf")

    async def wait_out(self):
        if not self.paused:
            return 0.0
        start = time.monotonic()
        left = self.until() - time.monotonic()
        try:
            await asyncio.wait_for(self.finished.wait(), None if left == float("inf") else max(1.0, left))
        except TimeoutError:
            self._resume(f"it took longer than {self.pause_min:g} min, replying again while it finishes")
        return time.monotonic() - start

    def plan(self, servers=False):
        downtime, memory = self.app.downtime, self.memory
        people = [uid for uid in self._pending_people() if uid in memory.last_user and uid in memory.last_channel]
        guilds = self.app.her_guilds() if servers and self.cfg.SERVER_NOTES else []
        return {"waiting": len(downtime.waiting), "people": people, "guilds": guilds}

    def _pending_people(self):
        memory = self.memory
        if not (memory.enabled and memory.notes):
            return []
        out = []
        for uid, d in memory.people.items():
            if (
                d.get("since_notes", 0) + d.get("heard", 0) >= 1
                and int(uid) not in memory.running
                and not d.get("frozen")
            ):
                out.append(int(uid))
        return out

    def _begin(self, kind):
        self.kind = kind
        self.running = self.paused = True
        self.stopping = False
        self.started = time.monotonic()
        self.finished.clear()

    def start(self, report, servers=False):
        if self.running:
            return None
        todo = self.plan(servers)
        self._begin("maintenance")
        self.app.tasks.spawn(self._run(todo, report), name="maintenance")
        return todo

    def start_practice(self, report, count):
        if self.running:
            return False
        self._begin("practice")
        self.app.tasks.spawn(self._practise(count, report), name="practice")
        return True

    async def _practise(self, count, report):
        token = gpu.FORCED.set(True)
        done, kept = [], []
        practice = self.app.practice
        try:
            for i in range(count):

                async def one():
                    row = await practice.practise()
                    if row is not None:
                        kept.append(row)

                if not await self._job(f"practising on an old chat ({i + 1}/{count})", one, done):
                    break
        except Exception:
            log.warning("practice failed", exc_info=True)
        finally:
            gpu.FORCED.reset(token)
            took = time.monotonic() - self.started
            self.last_practice = f"{len(done)} chats, {len(kept)} pairs kept in {took / 60:.1f} min" + (
                " (stopped early)" if self.stopping else ""
            )
            self.running, self.doing = False, ""
            self._resume("practice done")
            log.info("practice done: %s", self.last_practice)
        await report(f"**practice done** · {self.last_practice}")

    def stop(self):
        if not self.running:
            return "not running"
        self.stopping = True
        self._resume("stopped by hand")
        return "stopped, chat back on"

    def _resume(self, why):
        if self.paused:
            self.paused = False
            self.finished.set()
            log.info("replies back on (%s)", why)

    async def _job(self, what, make, done):
        if self.stopping:
            return False
        if self.paused and time.monotonic() >= self.until():
            self._resume(f"it took longer than {self.pause_min:g} min, replying again while it finishes")
        gpu.FORCED.set(self.paused)
        self.doing = what
        log.info("%s", what)
        try:
            await make()
            done.append(what)
        except Exception:
            log.warning("%s failed", what, exc_info=True)
        return True

    def workers(self):
        lanes = int(getattr(self.app.gpu, "lanes", 1) or 1)
        return max(1, lanes - 1)

    async def _pool(self, jobs, done):
        queue = list(jobs)

        async def worker():
            while queue and not self.stopping:
                what, make, undo = queue.pop(0)
                if not await self._job(what, make, done) and undo is not None:
                    undo()

        await asyncio.gather(*(worker() for _ in range(max(1, min(self.workers(), len(queue))))))
        for _what, _make, undo in queue:
            if undo is not None:
                undo()

    async def _run(self, todo, report):
        token = gpu.FORCED.set(True)
        done, memory, downtime = [], self.memory, self.app.downtime
        try:
            while downtime.working and not self.stopping:
                await asyncio.sleep(1)
            jobs = []
            while downtime.waiting:
                key = min(downtime.waiting, key=lambda k: downtime.waiting[k][0])
                spec = downtime.specs.get(key)
                row = downtime.take(key)
                jobs.append((row[2], row[1], lambda k=key, r=row, sp=spec: downtime.put_back(k, r, sp)))
            for uid in todo["people"]:
                user, channel = memory.last_user.get(uid), memory.last_channel.get(uid)
                if user is None or channel is None or uid in memory.running:
                    continue

                async def note(user=user, channel=channel):
                    memory.running.add(user.id)
                    await memory.update(user, channel)

                jobs.append((f"noting what's new about {memory.name_of(user)}", note, None))
            for guild in todo["guilds"]:
                if guild.id in self.app.servers.studying:
                    continue
                self.app.servers.studying.add(guild.id)
                jobs.append(
                    (
                        f"looking around {guild.name}",
                        lambda g=guild: self.app.servers.study(g),
                        lambda g=guild: self.app.servers.studying.discard(g.id),
                    )
                )
            downtime.working = "maintenance"
            try:
                await self._pool(jobs, done)
            finally:
                downtime.working = ""
                downtime.done += len(done)
            self.doing = "saving"
            await self.app.save()
            memory.expire(self.cfg.MEMORY_RETENTION_DAYS)
        except Exception:
            log.warning("maintenance failed", exc_info=True)
        finally:
            gpu.FORCED.reset(token)
            took = time.monotonic() - self.started
            self.last = f"{len(done)} jobs in {took / 60:.1f} min" + (" (stopped early)" if self.stopping else "")
            self.running, self.doing = False, ""
            self._resume("maintenance done")
            log.info("maintenance done: %s", self.last)
        await report(self._summary(done))

    def _summary(self, done):
        head = f"**maintenance done** · {self.last}"
        shown = [f"- {w}" for w in done[:25]]
        more = [f"-# and {len(done) - 25} more"] if len(done) > 25 else []
        return "\n".join([head, *shown, *more]) if done else head + " · nothing to do"

    def report(self):
        if self.running:
            mins = (time.monotonic() - self.started) / 60
            state = "chat paused" if self.paused else "chat on"
            return f"{self.kind}: {mins:.0f} min in, {state}, {self.doing or 'starting'}"
        return f"maintenance: last run {self.last}" if self.last else "maintenance: not run yet"
