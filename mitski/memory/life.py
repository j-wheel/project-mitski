import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from mitski.core import logs, voice
from mitski.core.component import Component
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu
from mitski.memory.embeddings import cosine

log = logs.get("life")

DEFAULT = Path(__file__).with_name("life_default.yaml")
WORD = re.compile(r"[a-zà-ÿ0-9']+")
STOP = {"the", "and", "you", "your", "with", "for", "what", "that", "this", "are", "was", "about", "how", "do", "does"}
# how well a message has to fit an entry: a key it says is a strong sign, a shared word a weak one
KEY_HIT = 3.0
WORD_HIT = 1.0
NEEDED = 3.0
ASKED_NEEDED = 2.0
# entries far behind the best match are left out
CLOSE_TO_BEST = 0.4
MEANING_WEIGHT = 6.0
MEANING_MIN = 0.45
# her own claims about her life: only then is a reply checked against what's true about her
SELF_TALK = re.compile(
    r"\b(?:i|im|i'm|ive|i've|id|i'd|my|mine|me|myself|we|our)\b.{0,40}?"
    r"\b(?:am|was|were|have|had|got|love|like|hate|live|grew|born|went|go|play|study|work|fav|favou?rite|is|are)\b"
    r"|\bmy\s+\w+",
    re.I,
)
CHECK_SCHEMA = {
    "type": "object",
    "properties": {"contradicts": {"type": "boolean"}, "what": {"type": "string", "maxLength": 160}},
    "required": ["contradicts", "what"],
    "additionalProperties": False,
}


@dataclass
class Entry:
    about: str
    keys: tuple
    fact: str
    words: frozenset

    @property
    def text(self):
        return f"{self.about}: {self.fact}"


def _stem(w):
    w = w.removesuffix("'s")
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _words(text):
    return {_stem(w) for w in WORD.findall(str(text or "").lower()) if len(w) > 2 and w not in STOP}


def _has(key, low):
    return re.search(r"(?<![\w])" + re.escape(key) + r"(?:'?s|es)?(?![\w])", low) is not None


def parse(data):
    data = data if isinstance(data, dict) else {}
    out = []
    for row in data.get("entries") or []:
        if not isinstance(row, dict) or not str(row.get("fact") or "").strip():
            continue
        about = str(row.get("about") or "").strip()
        keys = tuple(dict.fromkeys(str(k).strip().lower() for k in row.get("keys") or [] if str(k).strip()))
        fact = re.sub(r"\s+", " ", str(row["fact"])).strip()
        out.append(Entry(about, keys, fact, frozenset(_words(about) | {w for k in keys for w in _words(k)})))
    core = re.sub(r"\s+", " ", str(data.get("core") or "")).strip()
    return core, out


# her life story (config/life.yaml): a short core that's always in her prompt, and entries that only come in when
# they fit what's being talked about, so she answers questions about herself the same way every time
class Life(Component):
    def __init__(self, app):
        super().__init__(app)
        self.path = app.cfg.paths.config_dir / "life.yaml"
        self.core = ""
        self.entries = []
        self.vectors = {}

    @property
    def on(self):
        return bool(self.cfg.LIFE)

    def load(self):
        if not self.path.exists() and DEFAULT.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(DEFAULT, self.path)
            log.info("made %s, her life story: edit it to change what's true about her", self.path)
        try:
            self.core, self.entries = parse(yaml.safe_load(self.path.read_text(encoding="utf-8")))
        except (OSError, yaml.YAMLError):
            log.warning("couldn't read %s, going without her life story", self.path, exc_info=True)
            self.core, self.entries = "", []
        if self.entries:
            log.info("her life story: %d things about her", len(self.entries))

    def core_line(self):
        return say("persona.life_core", core=self.core) if self.on and self.core else ""

    # her own name says nothing about what's being asked ("mitski whats ur fav food"), so it's left out
    def _without_her_name(self, text):
        names = getattr(getattr(self.app, "messages", None), "own_names", lambda: [])() or []
        for name in sorted({str(n) for n in names if n and len(str(n)) >= 3}, key=len, reverse=True):
            text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", text, flags=re.I)
        return text

    def _lexical(self, text):
        low = self._without_her_name(str(text or "")).lower()
        words = _words(low)
        scores = []
        for e in self.entries:
            score = sum(KEY_HIT for k in e.keys if _has(k, low)) + WORD_HIT * len(words & e.words)
            scores.append(score)
        return scores

    async def relevant(self, text, asked=None, n=None):
        if not (self.on and self.entries and str(text or "").strip()):
            return []
        n = int(self.cfg.LIFE_FACTS if n is None else n)
        asked = voice.asked_about_her(text) if asked is None else asked
        scores = self._lexical(text)
        embed = self.memory.embed
        if embed.active:
            vectors = await self._vectors(embed)
            q = await embed.query(text) if vectors else None
            if q is not None:
                for i, v in enumerate(vectors):
                    sim = cosine(q, v)
                    if sim >= MEANING_MIN:
                        scores[i] += MEANING_WEIGHT * (sim - MEANING_MIN) / (1 - MEANING_MIN) + 1.0
        needed = ASKED_NEEDED if asked else NEEDED
        ranked = sorted(range(len(self.entries)), key=lambda i: -scores[i])
        best = scores[ranked[0]] if ranked else 0
        cut_off = max(needed, best * CLOSE_TO_BEST)
        return [self.entries[i] for i in ranked[:n] if scores[i] >= cut_off]

    # her life story's own vectors, made once per text: they aren't memories, so the memory cache would drop them
    async def _vectors(self, embed):
        missing = [e.text for e in self.entries if e.text not in self.vectors]
        if missing:
            made = await embed.vectors(missing)
            if not made or len(made) != len(missing):
                return None
            self.vectors.update(zip(missing, made, strict=True))
        return [self.vectors[e.text] for e in self.entries]

    def note(self, entries):
        if not entries:
            return ""
        return say("persona.life_note", facts=" ".join(e.fact for e in entries))

    @staticmethod
    def talks_about_herself(lines):
        return any(SELF_TALK.search(ln or "") for ln in lines)

    # does her draft say something about her life that isn't true? only asked when it's about herself and there's
    # something in her life story about it, and the helper only answers a yes/no and the true fact
    @gpu.as_job("life check")
    async def contradiction(self, lines, entries):
        if not (self.cfg.LIFE_CHECK and entries and lines and self.talks_about_herself(lines)):
            return ""
        out = await self.app.helper.ask_json(
            wording("persona.life_check_system"),
            say(
                "persona.life_check", facts="\n".join(f"- {e.fact}" for e in entries), reply=cut(" / ".join(lines), 500)
            ),
            CHECK_SCHEMA,
            80,
        )
        if not out or not out.get("contradicts"):
            return ""
        what = cut(str(out.get("what") or "").strip(), 160)
        log.info("her draft goes against her life story (%s): %s", what or "?", " | ".join(lines))
        return what or entries[0].fact

    def search(self, text):
        scores = self._lexical(text)
        ranked = sorted(range(len(self.entries)), key=lambda i: -scores[i])
        return [(self.entries[i], scores[i]) for i in ranked if scores[i] > 0][:8]
