from mitski.chat.policy import SAFE
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.storage import JsonFile

log = logs.get("filters")

STRICT, MODERATE, OFF = "strict", "moderate", "off"
LEVELS = (STRICT, MODERATE, OFF)
ABOUT = {
    STRICT: "safe search on: gifs up to pg, images with safe search strict",
    MODERATE: "gifs up to pg-13, images with safe search moderate",
    OFF: "no filter: gifs up to r and images unfiltered, only in age-restricted channels where everyone is a known "
    "adult (moderate everywhere else)",
}
GIPHY = {STRICT: "pg", MODERATE: "pg-13", OFF: "r"}


def lower(a, b):
    return a if LEVELS.index(a) <= LEVELS.index(b) else b


class MediaFilter(Component):
    def __init__(self, app):
        super().__init__(app)
        self.file = JsonFile(app.cfg.paths.data_file("media_filters.json"))
        self.levels = {}

    def load(self):
        saved = self.file.load()
        self.levels = {int(k): v for k, v in saved.items() if str(k).isdigit() and v in LEVELS}

    def set(self, key, level):
        if level == self.default:
            self.levels.pop(key, None)
        else:
            self.levels[key] = level
        self.file.save({str(k): v for k, v in self.levels.items()})
        log.info("media filter for %s is now %s", key, level)

    @property
    def default(self):
        level = str(self.cfg.MEDIA_FILTER or STRICT).lower()
        return level if level in LEVELS else STRICT

    def chosen(self, key):
        return self.levels.get(key, self.default)

    def cap(self, channel):
        policy = self.app.policy
        if policy.mode(channel) == SAFE:
            return STRICT
        if getattr(channel, "guild", None) is None or policy.minors_here(channel):
            return MODERATE
        is_nsfw = getattr(channel, "is_nsfw", None)
        return OFF if callable(is_nsfw) and is_nsfw() else MODERATE

    def level(self, channel):
        return lower(self.chosen(self.app.policy.key_of(channel)), self.cap(channel))

    def gif_rating(self, channel):
        return GIPHY[self.level(channel)]
