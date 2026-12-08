import asyncio
import json
import time

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.text import cut

log = logs.get("turns")

OUTCOME_SEC = 300


class TurnLog(Component):
    def __init__(self, app):
        super().__init__(app)
        self.path = app.cfg.paths.data_file("turns.jsonl")
        self.open = {}
        self.count = 0

    @property
    def on(self):
        return bool(self.cfg.TURN_LOG)

    def decided(self, channel, window, thought, motivation, target, joined, role="", reason="", gate=None):
        if not self.on or not window or self._private(window):
            return
        me = self.me.id if self.me else None
        row = {
            "t": round(time.time()),
            "decision": "join" if joined else "skip",
            "role": role,
            "reason": reason,
            "gate": gate,
            "motivation": motivation,
            "needed": int(self.cfg.THOUGHT_MIN_MOTIVATION),
            "thought": thought,
            "target": target,
            "chat": [
                ["you" if m.author.id == me else self.messages.call(m.author), cut(self.messages.text(m), 300)]
                for m in window
            ],
            "after": {"she_said": 0, "to_her": 0, "replies_to_her": 0, "reactions": 0, "others": 0},
        }
        key = object()
        self.open[key] = (channel.id, time.time(), row)
        asyncio.get_running_loop().call_later(OUTCOME_SEC, self.close, key)

    def saw(self, msg):
        if not self.open or msg.author.id == getattr(self.me, "id", None):
            return
        for cid, since, row in self.open.values():
            if cid != msg.channel.id:
                continue
            after = row["after"]
            after["others"] += 1
            ref = getattr(getattr(msg, "reference", None), "message_id", None)
            if ref is not None and ref in self._hers(cid, since):
                after["replies_to_her"] += 1
            elif self.app.addressing.talks_to_her(msg):
                after["to_her"] += 1

    def _hers(self, cid, since):
        return {mid for mid, e in list(self.app.reacted.mine.items()) if e["channel"] == cid and e["t"] >= since}

    def _private(self, window):
        people = {m.author for m in window if m.author.id != getattr(self.me, "id", None)}
        if self.app.ages.any_known_minor(people):
            return True
        return any(self.memory.opted_out(p) or p.id in self.cfg.ignored for p in people)

    def close_all(self):
        for key in list(self.open):
            self.close(key)

    def close(self, key):
        item = self.open.pop(key, None)
        if item is None:
            return
        cid, since, row = item
        hers = self._hers(cid, since)
        mine = self.app.reacted.mine
        row["after"]["she_said"] = len(hers)
        row["after"]["reactions"] = sum(len(e) for mid in hers for e in mine.get(mid, {}).get("by", {}).values())
        self._write(row)

    def _write(self, row):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            log.warning("couldn't save a turn", exc_info=True)
            return
        self.count += 1
        a = row["after"]
        log.debug(
            "%s (%d/5): she said %d, %d replies, %d to her, %d reactions",
            row["decision"],
            row["motivation"],
            a["she_said"],
            a["replies_to_her"],
            a["to_her"],
            a["reactions"],
        )
