import difflib
from collections import deque

from mitski.chat import guard
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say

log = logs.get("acks")

KEEP = 40
SHORT_WORDS = 7
SAME_WITHIN = 12
OPENER_WITHIN = 8
OPENER_TIMES = 2
SHOWN = 6
SIMILAR = 0.8


def opener(text):
    words = text.split()
    return words[0] if words else ""


class Acks(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("acks.json"), default=[])
        self.said = deque(maxlen=KEEP)

    def load(self):
        saved = self.file.load()
        self.said = deque((str(s) for s in saved if isinstance(s, str) and s.strip()), maxlen=KEEP)

    def short(self, line):
        said = guard.gist(line)
        return bool(said) and len(said.split()) <= SHORT_WORDS

    def lately(self):
        out = []
        for line in reversed(self.said):
            if line.lower() not in (o.lower() for o in out):
                out.append(line)
            if len(out) >= SHOWN:
                break
        return out

    def note(self):
        lately = self.lately()
        if not lately:
            return ""
        return say("chat.acks_lately", lines=", ".join(f'"{cut(s, 60)}"' for s in lately))

    def stale(self, lines):
        recent = [guard.gist(s) for s in self.said]
        same = recent[-SAME_WITHIN:]
        openers = [opener(s) for s in recent[-OPENER_WITHIN:]]
        for line in lines:
            if not self.short(line):
                continue
            said = guard.gist(line)
            if any(
                s == said or (len(said) >= 8 and difflib.SequenceMatcher(None, said, s).ratio() >= SIMILAR)
                for s in same
            ):
                return line
            first = opener(said)
            if first and openers.count(first) >= OPENER_TIMES:
                return line
        return None

    def remember(self, lines):
        kept = [ln.strip() for ln in lines if ln and self.short(ln)][:2]
        if not kept:
            return
        self.said.extend(kept)
        try:
            self.file.save(list(self.said))
        except OSError:
            log.debug("couldn't save acks.json", exc_info=True)
