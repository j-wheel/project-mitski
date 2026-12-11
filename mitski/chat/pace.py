import random

import discord

from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile

log = logs.get("pace")

JITTER = (0.7, 1.3)
SERVER, CHANNEL, DM, DEFAULT = "server", "channel", "dm", "default"


def words(minutes):
    if not minutes:
        return "her usual pace"
    size = abs(minutes)
    amount = f"{size:g} min" if size < 60 else f"{size / 60:g}h"
    return f"{amount} slower" if minutes > 0 else f"up to {amount} quicker"


def short(minutes):
    if not minutes:
        return "0"
    return f"{'+' if minutes > 0 else '-'}{abs(minutes):g}m"


class ReplyPace(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("reply_pace.json"))
        self.paces = {}

    def load(self):
        saved = self.file.load()
        self.paces = {}
        for k, v in saved.items():
            if not str(k).isdigit():
                continue
            try:
                self.paces[int(k)] = self.clamp(float(v))
            except (TypeError, ValueError):
                log.warning("reply_pace.json: %r isn't a number of minutes, skipping %s", v, k)

    @property
    def bounds(self):
        low, high = self.cfg.REPLY_PACE_RANGE
        return float(min(low, 0)), float(max(high, 0))

    def clamp(self, minutes):
        low, high = self.bounds
        return round(max(low, min(high, float(minutes))), 2)

    @property
    def default(self):
        return self.clamp(self.cfg.REPLY_PACE_MIN or 0)

    def set(self, key, minutes):
        if minutes is None:
            self.paces.pop(int(key), None)
        else:
            self.paces[int(key)] = self.clamp(minutes)
        self.file.save({str(k): v for k, v in sorted(self.paces.items())})
        log.info("reply pace for %s is now %s", key, "inherited" if minutes is None else short(self.paces[int(key)]))
        return self.paces.get(int(key))

    def own(self, key):
        return self.paces.get(int(key)) if key is not None else None

    def of(self, channel):
        if channel is None:
            return self.default, DEFAULT
        if channel.id in self.paces:
            kind = DM if isinstance(channel, (discord.DMChannel, discord.GroupChannel)) else CHANNEL
            return self.paces[channel.id], kind
        parent = getattr(channel, "parent_id", None)
        if parent in self.paces:
            return self.paces[parent], CHANNEL
        guild = getattr(getattr(channel, "guild", None), "id", None)
        if guild in self.paces:
            return self.paces[guild], SERVER
        return self.default, DEFAULT

    def minutes(self, channel):
        return self.of(channel)[0]

    def extra_wait(self, channel):
        minutes = self.minutes(channel)
        return minutes * 60 * random.uniform(*JITTER) if minutes > 0 else 0.0

    def head_start(self, channel):
        minutes = self.minutes(channel)
        return -minutes * 60 if minutes < 0 else 0.0

    def quick(self, channel):
        return self.minutes(channel) < 0
