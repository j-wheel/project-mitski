import re
from collections import Counter
from datetime import timedelta

import yaml

from mitski.config import template
from mitski.config.schema import OPTIONS, SECRET_KEYS, SECRETS
from mitski.core import logs
from mitski.core.storage import read_text, write_atomic
from mitski.core.texts import wording

log = logs.get("config")

DEFAULT_IDENTITY = wording("persona.identity")
LIVE_LISTS = {
    "CHANNELS": "channel ids she talks in (!addchannel / !delchannel / !listchannels change this live)",
    "MUTED_CHANNELS": "channel ids she's muted in: she doesn't read, talk, react or do anything there (!mute / !unmute change this live)",
    "AMOD": "user and role ids that can use the look-up commands (!mem, !feel, !mood, !stats, !models, !help) about anyone in the server they ask in, and nothing else (!addp / !delp / !listp change this live)",
    "IGNORE_USERS": "user ids she ignores completely (!ignoreuser / !unignoreuser / !listusers change this live)",
    "SLEEP_EXCLUDE": "server ids where she never goes to sleep by herself, and where her routine's sleep doesn't count "
    "either (!sleepexclude / !sleepinclude change this live)",
    "VOICE_EXCLUDE": "server ids where she never hops into a vc by herself, only when someone asks her to "
    "(!novoice / !yesvoice / !listnovoice change this live)",
    "DELAY_EXCLUDE": "server ids where she answers as fast as she can, with no delays, typing or slowing down "
    "(!nodelay / !yesdelay / !listnodelay change this live)",
    "MEMORY_OPTOUT": "user ids she keeps no memory about (!forgetme / !rememberme change this live for whoever has OWNER_ID, edit this list for anyone else)",
}
TRUE_WORDS = {"true", "yes", "on", "1"}
FALSE_WORDS = {"false", "no", "off", "0", ""}
PREFIX_MAX = 5


class ConfigError(Exception):
    pass


def prefix_problem(prefix):
    if not prefix or any(c.isspace() or c == "`" for c in prefix):
        return "the prefix can't be empty or have spaces or backticks in it"
    if len(prefix) > PREFIX_MAX:
        return f"keep the prefix to {PREFIX_MAX} characters or fewer"
    if prefix.isalnum():
        return "the prefix needs a symbol in it, otherwise normal chat gets read as commands"
    return None


LIVE_SETS = {
    "CHANNELS": "channels",
    "MUTED_CHANNELS": "muted",
    "AMOD": "amod",
    "IGNORE_USERS": "ignored",
    "SLEEP_EXCLUDE": "sleep_exclude",
    "VOICE_EXCLUDE": "voice_exclude",
    "DELAY_EXCLUDE": "no_delay",
    "MEMORY_OPTOUT": "memory_optout",
}


def _comment_of(line):
    quote, escaped = None, False
    for i, c in enumerate(line):
        if quote:
            if escaped:
                escaped = False
            elif c == "\\" and quote == '"':
                escaped = True
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1].isspace()):
            return line[i:]
    return ""


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_range(default):
    return isinstance(default, list) and len(default) == 2 and all(_number(v) for v in default)


def as_range(key, raw, default):
    values = list(raw) if isinstance(raw, (list, tuple)) else [raw]
    try:
        numbers = [float(v) if isinstance(default[0], float) or isinstance(v, float) else int(v) for v in values[:2]]
    except (TypeError, ValueError):
        numbers = []
    if not numbers:
        log.warning("%s: %r isn't a [min, max] range, using the default %r", key, raw, default)
        return list(default)
    low, high = (numbers[0], numbers[0]) if len(numbers) == 1 else sorted(numbers)
    return [low, high]


def coerce(key, raw):
    option = OPTIONS.get(key)
    if option is None:
        return raw
    default = option.default
    if raw is None:
        return default
    if isinstance(raw, str) and raw.strip().lower() in option.choices:
        return raw.strip().lower()
    if isinstance(raw, bool) and "off" in option.choices:
        return default if raw else "off"
    if isinstance(default, str) and option.choices:
        log.warning("%s: %r isn't one of %s, using %r", key, raw, ", ".join(option.choices), default)
        return default
    try:
        if isinstance(default, bool):
            if isinstance(raw, str):
                low = raw.strip().lower()
                if low in TRUE_WORDS | FALSE_WORDS:
                    return low in TRUE_WORDS
                raise ValueError(raw)
            return bool(raw)
        if isinstance(default, int):
            return int(raw)
        if isinstance(default, float):
            return float(raw)
        if is_range(default):
            return as_range(key, raw, default)
        if isinstance(default, list):
            return list(raw) if isinstance(raw, (list, tuple)) else [raw]
        if isinstance(default, str):
            return str(raw)
    except (TypeError, ValueError):
        log.warning("%s: %r isn't a valid value, using the default %r", key, raw, default)
        return default
    return raw


def repeated_keys(text):
    counts = Counter(re.findall(r"^([A-Za-z_][\w-]*)[ \t]*:", text, re.M))
    return sorted(k for k, n in counts.items() if n > 1)


def yaml_key_span(lines, key):
    start = next((i for i, ln in enumerate(lines) if re.match(rf"{re.escape(key)}\s*:", ln)), None)
    if start is None:
        return None
    end = start + 1
    rest = lines[start].split(":", 1)[1]
    if "[" in rest and "]" not in rest:
        while end < len(lines) and "]" not in lines[end - 1]:
            end += 1
    elif not re.sub(r"#.*", "", rest).strip():
        while end < len(lines) and re.match(r"\s*-\s", lines[end]):
            end += 1
    return start, end


class Settings:
    def __init__(self, values, paths=None):
        object.__setattr__(self, "_values", {k: coerce(k, values.get(k)) for k in OPTIONS})
        object.__setattr__(self, "_secrets", {k: str(values.get(k) or "").strip() for k in SECRET_KEYS})
        object.__setattr__(self, "paths", paths)
        object.__setattr__(self, "channels", {int(c) for c in self._values["CHANNELS"]})
        object.__setattr__(self, "muted", {int(c) for c in self._values["MUTED_CHANNELS"]})
        object.__setattr__(self, "amod", {int(i) for i in self._values["AMOD"]})
        object.__setattr__(self, "ignored", {int(u) for u in self._values["IGNORE_USERS"]})
        object.__setattr__(self, "sleep_exclude", {int(g) for g in self._values["SLEEP_EXCLUDE"]})
        object.__setattr__(self, "voice_exclude", {int(g) for g in self._values["VOICE_EXCLUDE"]})
        object.__setattr__(self, "no_delay", {int(g) for g in self._values["DELAY_EXCLUDE"]})
        object.__setattr__(self, "memory_optout", {int(u) for u in self._values["MEMORY_OPTOUT"]})
        problem = prefix_problem(self._values["COMMAND_PREFIX"])
        if problem:
            default = OPTIONS["COMMAND_PREFIX"].default
            log.warning("COMMAND_PREFIX: %s, using %r", problem, default)
            self._values["COMMAND_PREFIX"] = default

    @classmethod
    def from_dict(cls, values=None, paths=None):
        return cls(dict(values or {}), paths)

    @classmethod
    def load(cls, paths):
        made = []
        paths.config_dir.mkdir(parents=True, exist_ok=True)
        if not paths.config.exists():
            write_atomic(paths.config, template.render_config())
            made.append(paths.config)
        if not paths.keys.exists() and made:
            write_atomic(paths.keys, template.render_keys())
            made.append(paths.keys)
        if made:
            raise ConfigError(f"created {' and '.join(map(str, made))}, put your token in {paths.keys} and start again")
        values = _read_yaml(paths.config)
        for key in repeated_keys(read_text(paths.config)[0]):
            log.warning("%s is set more than once in %s, only the last one counts", key, paths.config.name)
        unknown = sorted(set(values) - set(OPTIONS) - set(SECRET_KEYS))
        if unknown:
            log.warning("unknown options in %s (typos?): %s", paths.config.name, ", ".join(unknown))
        values.update(_load_secrets(paths, values))
        return cls(values, paths)

    def __getattr__(self, name):
        values = object.__getattribute__(self, "_values")
        if name in values:
            return values[name]
        secrets = object.__getattribute__(self, "_secrets")
        if name in secrets:
            return secrets[name]
        raise AttributeError(f"no config option {name!r}")

    def __setattr__(self, name, value):
        if name in self._values:
            self._values[name] = coerce(name, value)
        else:
            object.__setattr__(self, name, value)

    def get(self, name, default=None):
        try:
            return getattr(self, name)
        except AttributeError:
            return default

    @property
    def identity_note(self):
        return (self.IDENTITY_NOTE or DEFAULT_IDENTITY).strip()

    @property
    def context_gap(self):
        return timedelta(minutes=self.CONTEXT_GAP_MIN)

    @property
    def dm_window(self):
        return self.DM_WINDOW_MIN * 60

    @property
    def dm_cooldown(self):
        return self.DM_COOLDOWN_H * 3600

    @property
    def dm_promise_cooldown(self):
        return self.DM_PROMISE_COOLDOWN_MIN * 60

    @property
    def reply_ping(self):
        return "auto" if self.REPLY_PING == "auto" else bool(self.REPLY_PING)

    @property
    def nitro(self):
        return "auto" if self.NITRO == "auto" else bool(self.NITRO)

    @property
    def llm_url(self):
        return str(self.LLM_URL).rstrip("/")

    def saved_list(self, key):
        try:
            return [int(v) for v in (_read_yaml(self.paths.config).get(key) or [])]
        except (OSError, yaml.YAMLError, ValueError, TypeError):
            return [int(v) for v in self._values.get(key) or []]

    def save_list(self, key, values):
        body, newline = read_text(self.paths.config)
        lines = body.split("\n")
        span = yaml_key_span(lines, key)
        kept = (_comment_of(lines[span[1] - 1]) or _comment_of(lines[span[0]])) if span else ""
        line = f"{key}: [{', '.join(str(v) for v in values)}]" + (
            f" {kept}" if kept else f" # {LIVE_LISTS[key]}" if LIVE_LISTS.get(key) else ""
        )
        if span:
            lines[span[0] : span[1]] = [line]
        else:
            lines.append(line)
        text = "\n".join(lines)
        if [int(v) for v in (yaml.safe_load(text) or {}).get(key) or []] != [int(v) for v in values]:
            raise ConfigError(f"couldn't write {key} to {self.paths.config}")
        write_atomic(self.paths.config, text, newline)
        self._values[key] = list(values)

    def refresh_live(self, key, before=()):
        attr = LIVE_SETS.get(key)
        if attr is not None:
            live = object.__getattribute__(self, attr)
            live.difference_update(int(v) for v in before)
            live.update(int(v) for v in self._values[key])

    def save_value(self, key, value):
        body, newline = read_text(self.paths.config)
        lines = body.split("\n")
        doc = OPTIONS[key].doc
        span = yaml_key_span(lines, key)
        if span:
            comment = _comment_of(lines[span[1] - 1]) or _comment_of(lines[span[0]])
            lines[span[0] : span[1]] = [f"{key}: {template.value(value)}" + (f" {comment}" if comment else "")]
        else:
            lines.append(f"{key}: {template.value(value)}" + (f" # {doc}" if doc else ""))
        text = "\n".join(lines)
        if (yaml.safe_load(text) or {}).get(key) != value:
            raise ConfigError(f"couldn't write {key} to {self.paths.config}")
        write_atomic(self.paths.config, text, newline)
        self._values[key] = value


def _read_yaml(path):
    try:
        data = yaml.safe_load(read_text(path)[0]) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} isn't valid yaml: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path} should be a list of KEY: value lines")
    return data


def _load_secrets(paths, values):
    if not paths.keys.exists():
        _move_secrets(paths, values)
    keys = _read_yaml(paths.keys) if paths.keys.exists() else {}
    out = {}
    for k in SECRET_KEYS:
        v = keys.get(k)
        if v not in (None, ""):
            out[k] = v
        elif values.get(k) not in (None, ""):
            log.warning("%s is still in %s, move it to %s", k, paths.config.name, paths.keys.name)
            out[k] = values[k]
    return out


def _move_secrets(paths, values):
    found = {k: values.get(k) for k in SECRET_KEYS if k in values}
    text = template.render_keys({k: v for k, v in found.items() if v not in (None, "")})
    written = {k: v for k, v in (yaml.safe_load(text) or {}).items() if v}
    if written != {k: str(v) for k, v in found.items() if v}:
        log.error("couldn't write %s cleanly, keeping the keys in %s for now", paths.keys, paths.config)
        return
    write_atomic(paths.keys, text)
    body, newline = read_text(paths.config)
    lines = body.split("\n")
    for k in found:
        span = yaml_key_span(lines, k)
        if span:
            del lines[span[0] : span[1]]
    write_atomic(paths.config, "\n".join(lines), newline)
    log.info("moved your token and api keys from %s to %s", paths.config.name, paths.keys.name)


__all__ = ["SECRETS", "ConfigError", "Settings", "coerce", "prefix_problem"]
