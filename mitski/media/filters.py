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
    OFF: "no filter: gifs up to r and images unfiltered, nsfw included, wherever ADULT_CONTENT allows explicit stuff "
    "and nobody in the chat is a minor (moderate everywhere else)",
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
        return OFF if policy.adult_ok(channel, minors=policy.minors_here(channel)) else MODERATE

    def level(self, channel):
        return lower(self.chosen(self.app.policy.key_of(channel)), self.cap(channel))

    def capped_by(self, channel):
        chosen, level = self.chosen(self.app.policy.key_of(channel)), self.level(channel)
        if LEVELS.index(level) >= LEVELS.index(chosen):
            return ""
        policy, setting = self.app.policy, self.cfg.ADULT_CONTENT
        if policy.mode(channel) == SAFE:
            why = "the chat is in safe mode"
        elif getattr(channel, "guild", None) is None:
            why = "it's a dm, and off only counts in server channels"
        elif setting == "never":
            why = "ADULT_CONTENT is never"
        elif policy.minors_here(channel):
            why = "not everyone talking there is known to be an adult (a minor, or AGE_ASSUME_MINOR)"
        else:
            why = "the channel isn't age-restricted (18+) on discord, and ADULT_CONTENT is nsfw_channels"
        return f"set to {chosen} but it's {level} there: {why}"

    def gif_rating(self, channel):
        return GIPHY[self.level(channel)]
