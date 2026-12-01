import logging
import time
from collections import Counter, defaultdict, deque

from mitski.core.logs import ROOT

BUCKET_SEC = 600
KEEP_SEC = 24 * 3600


class Activity:
    def __init__(self):
        self.buckets = defaultdict(Counter)

    def note(self, kind, amount=1, now=None):
        now = now or time.time()
        self.buckets[int(now // BUCKET_SEC * BUCKET_SEC)][kind] += amount
        if len(self.buckets) > KEEP_SEC // BUCKET_SEC + 6:
            oldest = now - KEEP_SEC - BUCKET_SEC
            for start in [b for b in self.buckets if b < oldest]:
                del self.buckets[start]

    def series(self, kinds, now=None):
        now = now or time.time()
        last = int(now // BUCKET_SEC * BUCKET_SEC)
        starts = range(last - KEEP_SEC + BUCKET_SEC, last + 1, BUCKET_SEC)
        return [{"t": s, **{k: round(self.buckets.get(s, Counter())[k], 1) for k in kinds}} for s in starts]

    def total(self, kind, since_sec=KEEP_SEC, now=None):
        now = now or time.time()
        return round(sum(c[kind] for start, c in self.buckets.items() if start >= now - since_sec), 1)


def short_name(name):
    if name == ROOT:
        return "core"
    return name.removeprefix(ROOT + ".")


class LogTap(logging.Handler):
    def __init__(self, keep=1500):
        super().__init__()
        self.lines = deque(maxlen=keep)
        self.listeners = set()
        self.loop = None
        self.count = 0

    def emit(self, record):
        try:
            msg = record.getMessage()
            if record.exc_info and record.exc_info[1] is not None:
                msg += f" ({type(record.exc_info[1]).__name__}: {record.exc_info[1]})"
            self.count += 1
            self.publish(
                {
                    "type": "log",
                    "id": self.count,
                    "t": record.created,
                    "level": record.levelname,
                    "name": short_name(record.name),
                    "msg": msg,
                }
            )
        except Exception:
            self.handleError(record)

    def publish(self, item):
        if item.get("type") == "log":
            self.lines.append(item)
        loop = self.loop
        if loop is not None and self.listeners and not loop.is_closed():
            loop.call_soon_threadsafe(self._push, item)

    def _push(self, item):
        for queue in list(self.listeners):
            if queue.qsize() < 1000:
                queue.put_nowait(item)
