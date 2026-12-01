import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

from mitski.core.storage import JsonFile

PIN_MIN = 6
PIN_MAX = 128
ITERATIONS = 600_000
SESSION_DAYS = 30
TRIES = 5
TRIES_ALL = 20
TRIES_WINDOW_SEC = 600


def pin_problem(pin):
    pin = str(pin or "")
    if len(pin) < PIN_MIN:
        return f"the PIN needs at least {PIN_MIN} characters"
    if len(pin) > PIN_MAX:
        return f"keep the PIN under {PIN_MAX} characters"
    if pin != pin.strip():
        return "the PIN can't start or end with a space"
    return None


def _derive(pin, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"), salt, iterations)


def _session_key(sid):
    return hashlib.sha256(str(sid).encode("utf-8")).hexdigest()


class Auth:
    def __init__(self, path, iterations=None):
        self.file = JsonFile(path)
        self.data = self.file.load()
        self.iterations = iterations or ITERATIONS
        self.failed = defaultdict(deque)
        self.failed_all = deque()
        if self.data.pop("token", None) is not None:
            self._save()
        self._forget_old_sessions()

    @property
    def pin_set(self):
        pin = self.data.get("pin")
        return isinstance(pin, dict) and bool(pin.get("hash")) and bool(pin.get("salt"))

    def _save(self):
        self.file.save(self.data)

    def set_pin(self, pin):
        problem = pin_problem(pin)
        if problem:
            raise ValueError(problem)
        salt = secrets.token_bytes(16)
        self.data["pin"] = {
            "algo": "pbkdf2_sha256",
            "iterations": self.iterations,
            "salt": salt.hex(),
            "hash": _derive(pin, salt, self.iterations).hex(),
            "set": round(time.time()),
        }
        self.data["sessions"] = {}
        self._save()

    def check_pin(self, pin):
        stored = self.data.get("pin") or {}
        if not self.pin_set or not isinstance(pin, str) or len(pin) > PIN_MAX:
            return False
        try:
            salt = bytes.fromhex(stored["salt"])
            want = bytes.fromhex(stored["hash"])
            iterations = int(stored.get("iterations") or self.iterations)
        except (KeyError, ValueError, TypeError):
            return False
        return hmac.compare_digest(_derive(pin, salt, iterations), want)

    def new_session(self):
        sid = secrets.token_urlsafe(32)
        self._forget_old_sessions()
        self.data.setdefault("sessions", {})[_session_key(sid)] = round(time.time() + SESSION_DAYS * 86400)
        self._save()
        return sid

    def valid(self, sid):
        if not sid or not self.pin_set:
            return False
        until = (self.data.get("sessions") or {}).get(_session_key(sid))
        return bool(until) and until > time.time()

    def end(self, sid):
        if (self.data.get("sessions") or {}).pop(_session_key(sid), None) is not None:
            self._save()

    def _forget_old_sessions(self):
        sessions = self.data.get("sessions") or {}
        now = time.time()
        old = [k for k, until in sessions.items() if not isinstance(until, (int, float)) or until <= now]
        for k in old:
            del sessions[k]
        if old:
            self._save()

    def _trim(self, times, now):
        while times and now - times[0] > TRIES_WINDOW_SEC:
            times.popleft()

    def wait_for(self, who, now=None):
        now = now or time.time()
        mine = self.failed[who]
        self._trim(mine, now)
        self._trim(self.failed_all, now)
        if len(mine) >= TRIES:
            return int(mine[0] + TRIES_WINDOW_SEC - now) + 1
        if len(self.failed_all) >= TRIES_ALL:
            return int(self.failed_all[0] + TRIES_WINDOW_SEC - now) + 1
        return 0

    def missed(self, who, now=None):
        now = now or time.time()
        self.failed[who].append(now)
        self.failed_all.append(now)

    def got_in(self, who):
        self.failed.pop(who, None)
