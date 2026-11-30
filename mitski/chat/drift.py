import time
from collections import deque

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile
from mitski.core.text import cut
from mitski.core.texts import say, wording
from mitski.llm import gpu

log = logs.get("drift")

# every DRIFT_EVERY replies, her helper model reads her last ones next to who she's meant to be and scores them:
# her voice, her facts, how human she comes across, and how well she holds a chat together. a low score (or one bad
# side) makes the reminder of who she is (PERSONA_ANCHOR) come in sooner for a while, with what to watch out for
SIDES = ("voice", "herself", "human", "coherent")
SCHEMA = {
    "type": "object",
    "properties": {
        **{side: {"type": "integer", "minimum": 1, "maximum": 5} for side in SIDES},
        "worst": {"type": "string", "maxLength": 200},
    },
    "required": [*SIDES, "worst"],
    "additionalProperties": False,
}
SAMPLE = 20
MIN_SAMPLE = 8
KEPT = 50
LOW = 3.6
BAD_SIDE = 2
BOOST_SEC = 3 * 3600
BOOSTED_AFTER = 2
SHOWN = 5
PERSONA_CHARS = 1500


class DriftCheck(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("drift.json"))
        self.data = {}
        self.recent = deque(maxlen=SAMPLE)
        self.since = 0
        self.running = False

    @property
    def on(self):
        return bool(self.cfg.DRIFT_CHECK)

    def load(self):
        self.data = self.file.load()

    def _save(self):
        self.file.save(self.data)

    def saw(self, said, lines):
        lines = [ln for ln in lines or [] if ln]
        if not lines:
            return
        self.recent.append((cut(str(said or ""), 160), cut(" / ".join(lines), 240)))
        self.since += 1
        if self.on and not self.running and self.since >= int(self.cfg.DRIFT_EVERY) and len(self.recent) >= MIN_SAMPLE:
            self.since = 0
            self.running = True
            self.app.tasks.spawn(self.check(), name="drift-check")

    def _who(self):
        app = self.app
        parts = [cut(self.cfg.PERSONA or "", PERSONA_CHARS), app.identity.line(), app.life.core_line()]
        if self.cfg.STYLE_NOTE:
            parts.append(self.cfg.STYLE_NOTE)
        return "\n".join(p for p in parts if p)

    @gpu.as_job("drift check")
    async def check(self):
        try:
            gpu.background()
            sample = "\n".join(say("drift.pair", them=them or "-", you=you) for them, you in list(self.recent))
            out = await self.app.helper.ask_json(
                wording("drift.system"), say("drift.check", who=self._who(), sample=sample), SCHEMA, 160
            )
            if not out:
                return None
            return self._keep(out)
        finally:
            self.running = False

    def _keep(self, out):
        scores = {side: max(1, min(5, int(out.get(side) or 3))) for side in SIDES}
        overall = round(sum(scores.values()) / len(scores), 2)
        worst = cut(str(out.get("worst") or "").strip(), 200)
        entry = {"t": time.time(), "scores": scores, "overall": overall, "worst": worst}
        self.data["checks"] = [*(self.data.get("checks") or []), entry][-KEPT:]
        low = overall < LOW or min(scores.values()) <= BAD_SIDE
        if low:
            self.data["boost_until"] = time.time() + BOOST_SEC
            self.data["lately"] = worst
            log.warning("she's drifting (%.1f/5, %s): %s", overall, scores, worst or "?")
            self.app.tasks.spawn(
                self.app.relay.post(f"**drift check** {overall}/5 · {self._sides(scores)}\n{worst}"), name="drift-post"
            )
        else:
            log.info("drift check: %.1f/5 %s", overall, scores)
        self._save()
        return entry

    @property
    def boosted(self):
        return self.on and time.time() < float(self.data.get("boost_until") or 0)

    @property
    def lately(self):
        return str(self.data.get("lately") or "") if self.boosted else ""

    def anchor_after(self, normal):
        return min(normal, BOOSTED_AFTER) if self.boosted and normal > 0 else normal

    @staticmethod
    def _sides(scores):
        return ", ".join(f"{side} {v}" for side, v in scores.items())

    def report(self):
        if not self.on:
            return "drift check: off"
        checks = (self.data.get("checks") or [])[-SHOWN:]
        if not checks:
            return f"drift check: none yet (every {self.cfg.DRIFT_EVERY} replies)"
        avg = sum(c["overall"] for c in checks) / len(checks)
        sides = {side: sum(c["scores"][side] for c in checks) / len(checks) for side in SIDES}
        line = (
            f"drift check: {avg:.1f}/5 over the last {len(checks)} ("
            + ", ".join(f"{side} {v:.1f}" for side, v in sides.items())
            + f"), last <t:{int(checks[-1]['t'])}:R>"
        )
        if self.boosted:
            line += f" · reminding her sooner for now: {self.lately or 'low score'}"
        return line
