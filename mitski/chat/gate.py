import json
import math
import re
from pathlib import Path

from mitski.chat.turns import looks_unfinished
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("gate")

LINES = 6
LORA_FLOOR = 0.25
DEFAULT_LORA_THRESHOLD = 0.5
YOU, THEM = "you", "them"
FEATURES = (
    "named_last",
    "named_recent",
    "she_spoke_last",
    "she_spoke_recently",
    "since_she_spoke",
    "question_last",
    "unfinished_last",
    "length_last",
    "them_lines",
)


def render(lines):
    return "\n".join(f"{who}: {text}" for who, text in lines[-LINES:])


def turn_prompt(fmt, lines):
    return fmt.instruct(wording("thoughts.turn_system"), say("thoughts.turn_task", chat=render(lines)))


def turn_answers():
    return wording("thoughts.turn_speak"), wording("thoughts.turn_quiet")


def names_her(text, names):
    low = (text or "").lower()
    return any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", low) for n in names if n)


def structure(lines, names):
    lines = lines[-LINES:]
    last = lines[-1][1] if lines else ""
    hers = [i for i, (who, _) in enumerate(lines) if who == YOU]
    since = (len(lines) - 1 - hers[-1]) if hers else LINES
    return [
        float(names_her(last, names)),
        float(any(names_her(t, names) for who, t in lines[-3:] if who == THEM)),
        float(bool(lines) and len(lines) >= 2 and lines[-2][0] == YOU),
        float(bool(hers)),
        since / LINES,
        float(last.rstrip().endswith("?")),
        float(looks_unfinished(last)),
        min(len(last), 200) / 200,
        sum(1 for who, _ in lines if who == THEM) / LINES,
    ]


def sigmoid(x):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, x))))


class GateModel:
    def __init__(self, data):
        self.w = data["w"]
        self.b = data["b"]
        self.mean = data["mean"]
        self.std = data["std"]
        self.threshold = data["threshold"]
        self.dims = data.get("dims")
        self.stats = data.get("stats", {})

    @classmethod
    def load(cls, path):
        try:
            return cls(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError):
            return None

    @property
    def reads_chat(self):
        return bool(self.dims)

    def chance(self, vector, struct):
        x = (list(vector) if self.reads_chat else []) + list(struct)
        if len(x) != len(self.w):
            return None
        z = self.b + sum(w * (v - m) / s for w, v, m, s in zip(self.w, x, self.mean, self.std, strict=True))
        return sigmoid(z)


class TurnGate(Component):
    def __init__(self, app):
        super().__init__(app)
        self.path = app.cfg.paths.style_file("turn_gate.json")
        self.model = None
        self.lora_threshold = DEFAULT_LORA_THRESHOLD
        self.checked = 0
        self.passed = 0
        self.asked_lora = 0

    def load(self):
        self.model = GateModel.load(self.path) if self.path.exists() else None
        if self.model is not None:
            log.info("turn gate loaded (threshold %.2f)", self.model.threshold)
        lora = self.app.cfg.paths.get("llm_turns_lora")
        info = Path(f"{lora}.json") if lora else None
        if info is not None and info.exists():
            try:
                self.lora_threshold = float(json.loads(info.read_text(encoding="utf-8"))["threshold"])
            except (OSError, ValueError, KeyError):
                log.warning("couldn't read %s, the turn lora uses %.2f", info.name, DEFAULT_LORA_THRESHOLD)

    @property
    def numpy_on(self):
        if not self.cfg.TURN_GATE or self.model is None:
            return False
        return not self.model.reads_chat or self.memory.embed.active

    @property
    def lora_on(self):
        return bool(self.cfg.TURN_GATE) and self.llm.has_turns_lora

    @property
    def on(self):
        return self.numpy_on or self.lora_on

    def _override(self, trained):
        override = float(self.cfg.TURN_GATE_THRESHOLD or 0)
        return override if override > 0 else trained

    @property
    def numpy_threshold(self):
        return self._override(self.model.threshold) if self.model else None

    @property
    def threshold(self):
        return self._override(self.lora_threshold if self.lora_on else self.model.threshold if self.model else 0.5)

    def lines_of(self, window):
        me = getattr(self.me, "id", None)
        return [(YOU if m.author.id == me else THEM, self.messages.text(m)) for m in window]

    async def chance(self, window):
        if not self.numpy_on:
            return None
        lines = self.lines_of(window)
        vector = []
        if self.model.reads_chat:
            vectors = await self.memory.embed.vectors([render(lines)])
            if not vectors:
                return None
            vector = vectors[0]
        return self.model.chance(vector, structure(lines, self.app.addressing.her_names()))

    @gpu.as_job("turn gate")
    async def decide(self, window):
        from mitski.llm.client import ModelUnavailable

        quick = await self.chance(window)
        if self.lora_on and (quick is None or quick >= LORA_FLOOR):
            try:
                p = await self.llm.turn_chance(turn_prompt(self.llm.fmt, self.lines_of(window)))
            except ModelUnavailable as e:
                log.warning(
                    "the turn lora got no answer from llama-server (%s), deciding without it this time. a 1-token "
                    "answer should take a second or two: if this keeps happening the server is stuck or out of "
                    "VRAM (watch Task Manager's shared GPU memory)",
                    e,
                )
                p = None
            if p is not None:
                self.asked_lora += 1
                return self._count(p >= self._override(self.lora_threshold)), p
        if quick is None:
            return None, None
        return self._count(quick >= self._override(self.model.threshold)), quick

    def _count(self, ok):
        self.checked += 1
        self.passed += ok
        return ok

    def report(self):
        if self.model is None and not self.lora_on:
            return "turn gate: not trained (python -m training.turn_gate)"
        if not self.on:
            return "turn gate: off"
        share = self.passed / self.checked if self.checked else 0
        how = f", the turn lora decided {self.asked_lora} of them" if self.lora_on else ""
        return (
            f"turn gate: {self.checked} checked, {share:.0%} let through to her thoughts "
            f"(threshold {self.threshold:.2f}){how}"
        )
