import re

from mitski.core import logs
from mitski.core.component import Component

log = logs.get("blacklist")

# the way she writes changes how a word looks (stretched letters, dropped apostrophes, caps) and people dodge
# filters with numbers for letters, so each letter also matches those
LOOKALIKE = {
    "a": "a@4",
    "e": "e3",
    "i": "i1!",
    "o": "o0",
    "s": "s$5z",
    "t": "t7",
    "l": "l1",
    "g": "g9",
    "b": "b8",
}
EDGE = r"[a-z0-9]"
SPLIT = re.compile(r"[,\n]+")
QUOTED = re.compile(r'"([^"]+)"|“([^”]+)”')
MAX_ENTRY = 60


def tidy(entry):
    return re.sub(r"\s+", " ", str(entry or "").strip().strip("\"'“”").lower())[:MAX_ENTRY]


def entries_in(text):
    quoted = [a or b for a, b in QUOTED.findall(text or "")]
    rest = QUOTED.sub(",", text or "")
    found = quoted + [p for p in SPLIT.split(rest)]
    out = []
    for e in (tidy(x) for x in found):
        if e and e not in out:
            out.append(e)
    return out


def _letter(c):
    if c.isalnum():
        chars = LOOKALIKE.get(c, c)
        return (f"[{re.escape(chars)}]" if len(chars) > 1 else re.escape(c)) + "+"
    if c == "'":
        return "'?"
    return re.escape(c)


# "doofus" also finds DOOFUS, dooofus, d00fus and doofuses, but not a word that only contains it. a * at either end
# lets it be part of a longer word ("doof*" finds doofy too), and the words of a phrase can be split any way
def pattern(entry):
    entry = tidy(entry)
    start, end = entry.startswith("*"), entry.endswith("*")
    words = [w for w in entry.strip("*").split(" ") if w]
    if not words:
        return None
    body = r"[\W_]+".join("".join(_letter(c) for c in w) for w in words)
    head = "" if start else f"(?<!{EDGE})"
    tail = f"{EDGE}*" if end else f"(?:e?s)?(?!{EDGE})"
    return head + body + tail


class Blacklist(Component):
    def __init__(self, app):
        super().__init__(app)
        self._compiled = ((), [])

    @property
    def entries(self):
        return [e for e in (tidy(x) for x in self.cfg.BLACKLIST or []) if e]

    def _patterns(self):
        entries = tuple(self.entries)
        if self._compiled[0] != entries:
            compiled = []
            for e in entries:
                p = pattern(e)
                if p:
                    compiled.append((e, re.compile(p, re.I)))
            self._compiled = (entries, compiled)
        return self._compiled[1]

    def found(self, text):
        text = str(text or "")
        return [e for e, p in self._patterns() if p.search(text)]

    def found_in(self, lines):
        out = []
        for ln in lines or []:
            out += [e for e in self.found(ln) if e not in out]
        return out

    def clean(self, lines, where=""):
        kept = [ln for ln in lines if not self.found(ln)]
        if len(kept) < len(lines):
            log.info(
                "held back %d line(s) with blacklisted words%s", len(lines) - len(kept), f" in {where}" if where else ""
            )
        return kept

    def _save(self, entries):
        self.cfg.BLACKLIST = entries
        self.cfg.save_value("BLACKLIST", entries)

    def add(self, entries):
        have, added = self.entries, []
        for e in entries:
            if e not in have:
                have.append(e)
                added.append(e)
        if added:
            self._save(have)
        return added

    def remove(self, entries):
        have = self.entries
        gone = [e for e in entries if e in have]
        if gone:
            self._save([e for e in have if e not in gone])
        return gone
