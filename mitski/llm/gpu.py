import asyncio
import contextvars
import functools
import heapq
import itertools
import time

REPLY, HELPER, BACKGROUND = 0, 1, 2
PRIORITY = contextvars.ContextVar("gpu_priority", default=HELPER)
JOB = contextvars.ContextVar("gpu_job", default="")
FORCED = contextvars.ContextVar("gpu_forced", default=False)


def background():
    if not FORCED.get():
        PRIORITY.set(BACKGROUND)


def as_job(name):
    def wrap(fn):
        @functools.wraps(fn)
        async def run(*args, **kwargs):
            token = JOB.set(name)
            try:
                return await fn(*args, **kwargs)
            finally:
                JOB.reset(token)

        return run

    return wrap


class GpuLock:
    def __init__(self, quiet=20.0, max_wait=180.0):
        self.quiet = quiet
        self.max_wait = max_wait
        self.last_busy = 0.0
        self.lanes = 1
        self._counts = {REPLY: 0, HELPER: 0, BACKGROUND: 0}
        self._queue = []
        self._order = itertools.count()
        self.holder_job = ""
        self._wanted = None
        self._entered = {}

    def set_lanes(self, n):
        self.lanes = max(1, int(n or 1))
        self._wake()

    def held(self):
        return sum(self._counts.values())

    def locked(self):
        return self.held() > 0

    def waiting(self, above=BACKGROUND):
        return sum(1 for p, _, fut in self._queue if p < above and not fut.done())

    def _fits(self, p):
        if self.held() >= self.lanes:
            return False
        others = self._counts[HELPER] + self._counts[BACKGROUND]
        return p == REPLY or self.lanes == 1 or others < self.lanes - 1

    def _ahead(self, p):
        return any(q <= p and not fut.done() for q, _, fut in self._queue)

    async def acquire(self, priority=None):
        p = min(max(int(PRIORITY.get() if priority is None else priority), REPLY), BACKGROUND)
        if p == BACKGROUND:
            await self._wait_for_quiet()
        if self._fits(p) and not self._ahead(p):
            self._counts[p] += 1
        else:
            if p == REPLY and self._counts[BACKGROUND]:
                self._make_way()
            await self._queue_up(p)
        if p < BACKGROUND:
            self.last_busy = time.monotonic()
        return p

    async def _wait_for_quiet(self):
        start = time.monotonic()
        while True:
            now = time.monotonic()
            left = min(self.quiet - (now - self.last_busy), self.max_wait - (now - start))
            if left <= 0:
                return
            await asyncio.sleep(left)

    async def _queue_up(self, p):
        fut = asyncio.get_running_loop().create_future()
        heapq.heappush(self._queue, (p, next(self._order), fut))
        try:
            await fut
        except asyncio.CancelledError:
            if fut.done() and not fut.cancelled():
                self.release(p)
            raise

    def interruptible(self):
        if self._wanted is None or self._wanted.done():
            self._wanted = asyncio.get_running_loop().create_future()
        return self._wanted

    def _make_way(self):
        if self._wanted is not None and not self._wanted.done():
            self._wanted.set_result(None)

    def release(self, p=HELPER):
        self._counts[p] = max(0, self._counts[p] - 1)
        if p < BACKGROUND:
            self.last_busy = time.monotonic()
        if not self._counts[BACKGROUND]:
            self._wanted = None
        self._wake()

    def _wake(self):
        while self._queue:
            p, _, fut = self._queue[0]
            if fut.done():
                heapq.heappop(self._queue)
                continue
            if not self._fits(p):
                return
            heapq.heappop(self._queue)
            self._counts[p] += 1
            fut.set_result(None)

    def at(self, priority):
        return _Held(self, priority)

    async def __aenter__(self):
        p = await self.acquire()
        self._entered.setdefault(asyncio.current_task(), []).append(p)
        return self

    async def __aexit__(self, *exc):
        task = asyncio.current_task()
        held = self._entered.get(task) or [HELPER]
        p = held.pop()
        if not held:
            self._entered.pop(task, None)
        self.release(p)


class _Held:
    def __init__(self, lock, priority):
        self.lock, self.priority, self.p = lock, priority, HELPER

    async def __aenter__(self):
        self.p = await self.lock.acquire(self.priority)
        return self

    async def __aexit__(self, *exc):
        self.lock.release(self.p)
