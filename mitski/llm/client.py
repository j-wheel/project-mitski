import asyncio
import contextlib
import json
import math
import os
import re
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

from mitski.chat.gate import turn_answers
from mitski.core import logs
from mitski.core.component import Component
from mitski.core.metrics import Metrics
from mitski.llm import gpu, prompt_format, template

log = logs.get("llm")

THINKING = {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.0}
OPENAI_NAMES = {"openai", "openai-compatible", "oai", "ollama", "lmstudio", "lm studio", "vllm"}
OPENAI_STOPS = 4
REFUSED = re.compile(r"lora|adapter|slot", re.I)
BACKGROUND_TIMEOUT = 3
SLOW_SEC = 20.0
SLOW_TOKENS_PER_SEC = 5.0
CHARS_PER_TOKEN = 3.0
CTX_MARGIN = 256
DRY_RANGE = 256
SMALL_CTX = 12288
SENTENCE_END = re.compile(r"[.!?…](?=\s|$)")
SLACK = 1.5
SLACK_EXTRA = 10
SLACK_FROM = 30


def lora_label(path):
    name = os.path.basename(path)
    try:
        made = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(path)))
    except OSError:
        return name
    return f"{name} ({made})"


def tokens_guess(text):
    return int(len(text or "") / CHARS_PER_TOKEN) + 1


def thinking_switch(on):
    return {"enable_thinking": bool(on), "thinking": bool(on)}


def stopped_at_limit(data, n=None):
    if not isinstance(data, dict):
        return False
    if "stop_type" in data or "stopped_limit" in data:
        return data.get("stop_type") == "limit" or bool(data.get("stopped_limit"))
    return n is not None and int(data.get("tokens_predicted") or 0) >= n


def loosened(schema):
    if isinstance(schema, list):
        return [loosened(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: loosened(v) for k, v in schema.items()}
    limit = schema.get("maxLength")
    if isinstance(limit, int) and limit >= SLACK_FROM:
        out["maxLength"] = int(limit * SLACK) + SLACK_EXTRA
    return out


def trim_words(text, limit):
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.end() for m in SENTENCE_END.finditer(head)]
    if ends and ends[-1] >= limit * 0.5:
        return head[: ends[-1]].strip()
    space = head.rfind(" ")
    if space >= limit * 0.6 and not text[limit].isspace():
        head = head[:space]
    return head.rstrip(" ,;:-")


def fitted(value, schema):
    if not isinstance(schema, dict):
        return value
    if isinstance(value, str) and isinstance(schema.get("maxLength"), int):
        return trim_words(value, schema["maxLength"])
    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        return {k: fitted(v, schema["properties"].get(k)) for k, v in value.items()}
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        return [fitted(v, schema["items"]) for v in value]
    return value


def fitted_json(content, schema):
    try:
        value = json.loads(content)
    except (TypeError, ValueError):
        return content
    fixed = fitted(value, schema)
    return content if fixed == value else json.dumps(fixed, ensure_ascii=False)


def drop_unfinished(text):
    lines = [ln for ln in (text or "").rstrip().split("\n") if ln.strip()]
    if len(lines) > 1:
        return "\n".join(lines[:-1])
    ends = list(SENTENCE_END.finditer(text or ""))
    if ends:
        return text[: ends[-1].end()].strip()
    words = (text or "").strip().split(" ")
    return " ".join(words[:-1]).rstrip(" ,;:-") if len(words) > 2 else (text or "").strip()


class ModelUnavailable(Exception):
    pass


@dataclass
class Breaker:
    after: int
    pause: float
    failures: int = 0
    paused_until: float = 0.0

    @property
    def open(self):
        return time.monotonic() < self.paused_until

    def failed(self):
        self.failures += 1
        if self.failures >= self.after and not self.open:
            self.paused_until = time.monotonic() + self.pause
            return True
        return False

    def worked(self):
        self.failures = 0
        self.paused_until = 0.0


@dataclass
class ServerInfo:
    slots: int = 1
    lora: list = field(default_factory=list)
    turns: list = field(default_factory=list)
    turn_tokens: tuple = ()
    checked: bool = False
    n_ctx: int = 0
    model: str = ""


def is_turns_lora(path):
    return "turns" in os.path.basename(str(path or "")).lower()


def speak_share(data, tokens):
    probs = (data or {}).get("completion_probabilities") or []
    if not probs or len(tokens) != 2:
        return None
    first = probs[0]
    seen = {}
    for p in [first, *(first.get("top_logprobs") or first.get("top_probs") or [])]:
        if "id" in p and ("logprob" in p or "prob" in p):
            seen[p["id"]] = math.exp(p["logprob"]) if "logprob" in p else p["prob"]
    for p in first.get("probs") or []:
        word = str(p.get("tok_str", "")).strip().lower()
        for tid, label in tokens:
            if word and label.startswith(word):
                seen.setdefault(tid, float(p.get("prob") or 0))
    speak, quiet = (seen.get(tid, 0.0) for tid, _label in tokens)
    return speak / (speak + quiet) if speak + quiet > 0 else None


def from_openai(data):
    data = data if isinstance(data, dict) else {}
    choice = (data.get("choices") or [{}])[0]
    text = prompt_format.strip_thinking((choice.get("message") or {}).get("content") or "")
    usage = data.get("usage") or {}
    cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    made = int(usage.get("completion_tokens") or 0)
    out = {
        "content": text,
        "tokens_predicted": made,
        "stop_type": "limit" if choice.get("finish_reason") == "length" else "eos",
        "timings": {
            "prompt_n": max(0, int(usage.get("prompt_tokens") or 0) - cached),
            "cache_n": cached,
            "predicted_n": made,
        },
    }
    first = ((choice.get("logprobs") or {}).get("content") or [None])[0]
    if first:
        out["completion_probabilities"] = [
            {
                "probs": [
                    {"tok_str": t.get("token", ""), "prob": math.exp(float(t.get("logprob", -99)))}
                    for t in first.get("top_logprobs") or []
                ]
            }
        ]
    return out


TURN_PROBS = 10
TURN_TIMEOUT_SEC = 20
WAITED_SEC = 1.0
JOBS_SHOWN = 8
PRIME_MIN_TOKENS = 256
DROP_MAX = 3
DROPPED = object()


def with_primed(data, primed):
    if not isinstance(primed, dict) or not isinstance(data, dict):
        return data
    t, p = data.get("timings") or {}, primed.get("timings") or {}
    new = int(t.get("prompt_n") or 0) + int(p.get("prompt_n") or 0)
    return {**data, "timings": {**t, "prompt_n": new, "cache_n": int(p.get("cache_n") or 0)}}


class GpuUse:
    def __init__(self):
        self.started = time.monotonic()
        self.jobs = {}
        self.behind = {}

    def _job(self, job, background):
        return self.jobs.setdefault(
            job,
            {
                "calls": 0,
                "wait": 0.0,
                "max_wait": 0.0,
                "run": 0.0,
                "new": 0,
                "out": 0,
                "background": background,
                "dropped": 0,
                "dropped_run": 0.0,
            },
        )

    def dropped(self, job, run):
        j = self._job(job, True)
        j["dropped"] += 1
        j["dropped_run"] += run

    def add(self, job, wait, run, data, background=False, behind=""):
        t = (data.get("timings") or {}) if isinstance(data, dict) else {}
        j = self._job(job, background)
        j["calls"] += 1
        j["wait"] += wait
        j["max_wait"] = max(j["max_wait"], wait)
        j["run"] += run
        j["new"] += int(t.get("prompt_n") or 0)
        j["out"] += int(t.get("predicted_n") or 0)
        if behind and wait >= WAITED_SEC and not background:
            b = self.behind.setdefault(behind, [0, 0.0])
            b[0] += 1
            b[1] += wait

    def report(self):
        if not self.jobs:
            return ["gpu: no model calls yet"]
        up = max(1.0, time.monotonic() - self.started)
        busy = sum(j["run"] for j in self.jobs.values())
        lines = [f"gpu: busy {busy / up:.0%} of the time since start. by job, most gpu time first:"]
        for name, j in sorted(self.jobs.items(), key=lambda kv: -kv[1]["run"])[:JOBS_SHOWN]:
            n = max(1, j["calls"])
            note = " (waits for a quiet gpu on purpose)" if j["background"] else ""
            dropped = (
                f" · stopped {j['dropped']}× for a reply ({j['dropped_run'] / j['dropped']:.0f}s in, then again later)"
                if j["dropped"]
                else ""
            )
            lines.append(
                f"  {name}: {j['calls']} calls · waited {j['wait'] / n:.1f}s avg, {j['max_wait']:.0f}s max{note} · ran "
                f"{j['run'] / n:.1f}s avg · {j['new'] // n} new tokens in, {j['out'] // n} out{dropped}"
            )
        if self.behind:
            stuck = sorted(self.behind.items(), key=lambda kv: -kv[1][1])
            lines.append(
                "calls that had to wait were stuck behind: "
                + ", ".join(f"{name} {n}× ({total / n:.0f}s each)" for name, (n, total) in stuck[:JOBS_SHOWN])
            )
        return lines


class LlamaClient(Component):
    def __init__(self, app):
        super().__init__(app)
        self.use_format(prompt_format.from_config(app.cfg))
        self.info = ServerInfo()
        self.breaker = Breaker(self.cfg.LLM_PAUSE_AFTER, self.cfg.LLM_PAUSE_SEC)
        self.slot_of = OrderedDict()
        self.busy_slots = Counter()
        self.cache_stats = {"calls": 0, "prompt": 0, "cached": 0}
        self.gpu_use = GpuUse()

    def use_format(self, fmt):
        self.fmt = fmt
        self.fmt_inline = fmt.with_placement("inline")

    @property
    def qwen(self):
        return self.fmt.family == "qwen"

    @property
    def openai(self):
        return str(self.cfg.LLM_API or "").strip().lower() in OPENAI_NAMES

    @property
    def raw_prompts(self):
        return not self.openai

    def _headers(self):
        key = str(self.cfg.get("LLM_KEY") or "").strip()
        return {"Authorization": f"Bearer {key}"} if key else {}

    @property
    def url(self):
        return self.cfg.llm_url

    def prompt(self, turns, persona=None, notes=None, reopen=False, n_predict=None):
        persona = persona or self.cfg.PERSONA
        text = self.fmt.chat(persona, turns, notes, reopen=reopen)
        room = self.room(n_predict or self.cfg.MAX_TOKENS)
        if room is None or tokens_guess(text) <= room:
            return text
        turns, dropped = list(turns), 0
        while len(turns) > 2 and tokens_guess(text) > room:
            turns, dropped = turns[1:], dropped + 1
            text = self.fmt.chat(persona, turns, notes, reopen=reopen)
        log.info(
            "her prompt didn't fit the model's %d-token context, left out the %d oldest messages",
            self.info.n_ctx,
            dropped,
        )
        return text

    def stable_start(self, turns, persona=None, notes=None):
        return self.fmt.stable_start(persona or self.cfg.PERSONA, turns, notes)

    def _prime_payload(self, payload, stable):
        prompt = payload["prompt"]
        if self.openai or not stable or len(stable) >= len(prompt) or not prompt.startswith(stable):
            return None
        if tokens_guess(stable) < PRIME_MIN_TOKENS:
            return None
        out = {k: v for k, v in payload.items() if k not in ("json_schema", "n_probs")}
        out.update(prompt=stable, n_predict=0)
        return out

    async def _post_unless_wanted(self, payload, timeout, lock):
        if lock is None:
            return await asyncio.wait_for(self._post(payload), timeout)
        call = asyncio.ensure_future(asyncio.wait_for(self._post(payload), timeout))
        wanted = lock.interruptible()
        try:
            await asyncio.wait({call, wanted}, return_when=asyncio.FIRST_COMPLETED)
        except asyncio.CancelledError:
            call.cancel()
            raise
        if call.done():
            return call.result()
        call.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await call
        return DROPPED

    async def _prime(self, payload, timeout):
        try:
            return await asyncio.wait_for(self._post(payload), timeout)
        except (aiohttp.ClientError, TimeoutError) as e:
            log.debug("couldn't send the start of her prompt ahead (%r), sending it whole", e)
            return None

    def room(self, n_predict):
        return self.info.n_ctx - n_predict - CTX_MARGIN if self.info.n_ctx else None

    def room_chars(self, reserved_tokens, default):
        room = self.room(reserved_tokens)
        return default if room is None else max(2000, min(default, int(room * CHARS_PER_TOKEN)))

    def _sampling(self, helper, thinking):
        if thinking:
            return dict(THINKING)
        if helper:
            return {
                "temperature": 0.2,
                "top_p": 0.8 if self.qwen else 1.0,
                "top_k": 20 if self.qwen else 0,
                "min_p": 0.0 if self.qwen else 0.05,
                "presence_penalty": 0.0,
            }
        cfg = self.cfg
        out = {
            "temperature": cfg.TEMPERATURE,
            "top_p": cfg.TOP_P,
            "top_k": cfg.TOP_K,
            "min_p": cfg.MIN_P,
            "presence_penalty": cfg.PRESENCE_PENALTY,
        }
        if cfg.DRY_MULTIPLIER > 0:
            out.update(
                dry_multiplier=cfg.DRY_MULTIPLIER,
                dry_base=cfg.DRY_BASE,
                dry_allowed_length=cfg.DRY_ALLOWED_LENGTH,
                dry_penalty_last_n=DRY_RANGE,
            )
        return out

    def slot_for(self, helper, key=None):
        slots = self.info.slots
        if slots < 2:
            return None
        if helper:
            return slots - 1
        chat = slots - 1
        if chat == 1:
            return 0
        key = "-" if key is None else key
        if key in self.slot_of:
            self.slot_of.move_to_end(key)
            return self.slot_of[key]
        taken = set(self.slot_of.values())
        free = [s for s in range(chat) if s not in taken]
        if free:
            slot = free[0]
        else:
            _, slot = self.slot_of.popitem(last=False)
        self.slot_of[key] = slot
        return slot

    def claim_slot(self, preferred, helper):
        if preferred is None:
            return None
        if not self.busy_slots[preferred]:
            self.busy_slots[preferred] += 1
            return preferred
        n = self.info.slots
        order = list(range(n - 1, -1, -1)) if helper else list(range(n))
        slot = next((s for s in order if not self.busy_slots[s]), preferred)
        self.busy_slots[slot] += 1
        return slot

    def free_slot(self, slot):
        if slot is not None and self.busy_slots[slot] > 0:
            self.busy_slots[slot] -= 1

    def cache_report(self):
        c = self.cache_stats
        if not c["calls"]:
            return "prompt cache: no replies yet"
        share = c["cached"] / max(1, c["prompt"] + c["cached"])
        return (
            f"prompt cache: {share:.0%} of her reply prompts came from cache over {c['calls']} replies "
            f"({c['prompt'] // c['calls']} new tokens per reply on average), {self.info.slots} slot(s)"
        )

    def _note_cache(self, data, helper):
        t = data.get("timings") or {} if isinstance(data, dict) else {}
        new, cached = int(t.get("prompt_n") or 0), int(t.get("cache_n") or 0)
        if not (new or cached):
            return
        if not helper:
            self.cache_stats["calls"] += 1
            self.cache_stats["prompt"] += new
            self.cache_stats["cached"] += cached
        log.debug("%s prompt: %d new tokens, %d from cache", "helper" if helper else "reply", new, cached)

    def _payload(
        self,
        prompt,
        temperature,
        n_predict,
        json_schema,
        helper,
        stop,
        thinking,
        lora_scale,
        cache_key=None,
        turns=False,
    ):
        payload = {
            "prompt": prompt,
            "n_predict": n_predict or self.cfg.MAX_TOKENS,
            **self._sampling(helper, thinking),
            "repeat_penalty": 1.0 if helper else self.cfg.REPEAT_PENALTY,
            "stop": self.fmt.stop + list(stop or []),
            "cache_prompt": True,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if self.info.lora or self.info.turns:
            scale = 0.0 if helper or turns else (self.cfg.LORA_SCALE if lora_scale is None else lora_scale)
            payload["lora"] = [{"id": i, "scale": scale} for i in self.info.lora] + [
                {"id": i, "scale": 1.0 if turns else 0.0} for i in self.info.turns
            ]
        slot = self.slot_for(helper, cache_key)
        if slot is not None:
            payload["id_slot"] = slot
        if json_schema is not None:
            payload["json_schema"] = loosened(json_schema)
        return payload

    async def generate(
        self,
        prompt,
        temperature=None,
        n_predict=None,
        json_schema=None,
        helper=False,
        stop=None,
        thinking=False,
        raw=False,
        lora_scale=None,
        cache_key=None,
        background=False,
        turns=False,
        probs=0,
        stable=None,
        timeout=None,
    ):
        if self.breaker.open:
            Metrics.event("model_paused")
            raise ModelUnavailable(f"llama-server at {self.url} failed {self.breaker.failures} times in a row")
        payload = self._payload(
            prompt, temperature, n_predict, json_schema, helper, stop, thinking, lora_scale, cache_key, turns
        )
        if probs:
            payload["n_probs"] = probs
        prime = self._prime_payload(payload, stable)
        preferred = payload.get("id_slot")
        room = self.room(payload["n_predict"])
        if room is not None and tokens_guess(prompt) > room:
            log.warning(
                "a %s prompt is about %d tokens, more than fits the model's %d-token context with %d for the answer: "
                "start llama-server with a bigger -c",
                "helper" if helper else "reply",
                tokens_guess(prompt),
                self.info.n_ctx,
                payload["n_predict"],
            )
        priority = gpu.BACKGROUND if background else None if helper else gpu.REPLY
        background = background or (helper and gpu.PRIORITY.get() == gpu.BACKGROUND)
        timeout = timeout or self.cfg.LLM_TIMEOUT_SEC * (BACKGROUND_TIMEOUT if background else 1)
        job = gpu.JOB.get() or ("helper" if helper else "reply")
        lock = self.app.gpu
        behind = lock.holder_job if lock.locked() else ""
        start, drops = time.monotonic(), 0
        while True:
            async with lock.at(priority) as held:
                sent = time.monotonic()
                lock.holder_job = job
                primed = None
                droppable = held.p == gpu.BACKGROUND and drops < DROP_MAX
                slot = self.claim_slot(preferred, helper)
                if slot is not None:
                    payload["id_slot"] = slot
                    if prime is not None:
                        prime["id_slot"] = slot
                try:
                    if prime is not None:
                        primed = await self._prime(prime, timeout)
                    data = await self._post_unless_wanted(payload, timeout, lock if droppable else None)
                except (aiohttp.ClientError, TimeoutError) as e:
                    self._failed(e, background, time.monotonic() - sent, tokens_guess(prompt))
                    raise ModelUnavailable(f"{type(e).__name__}: {e}" if str(e) else type(e).__name__) from e
                finally:
                    self.free_slot(slot)
                    lock.holder_job = ""
            if data is not DROPPED:
                break
            drops += 1
            self.gpu_use.dropped(job, time.monotonic() - sent)
            log.info(
                "stopped a %s call %.0fs in so a reply could go first, it goes again once it's quiet (%d/%d%s)",
                job,
                time.monotonic() - sent,
                drops,
                DROP_MAX,
                ", next time it's let finish" if drops >= DROP_MAX else "",
            )
        self.breaker.worked()
        took = time.monotonic() - sent
        counted = with_primed(data, primed)
        self.gpu_use.add(job, sent - start, took, counted, background, behind)
        activity = getattr(self.app, "activity", None)
        if activity is not None:
            activity.note("gpu", took / 60)
        self._note_cache(counted, helper or priority == gpu.BACKGROUND)
        if took >= SLOW_SEC:
            self._slow(took, counted, "think" if thinking else "helper" if helper else "reply")
        Metrics.llm_call("think" if thinking else "helper" if helper else "reply", time.monotonic() - start)
        self._trace("thinking" if thinking else job, prompt, data, took, payload.get("json_schema") is not None)
        if json_schema is not None and isinstance(data, dict):
            data["content"] = fitted_json(data.get("content", ""), json_schema)
        if raw:
            return data
        text = data.get("content", "")
        if not helper and payload.get("json_schema") is None and stopped_at_limit(data, payload["n_predict"]):
            log.info("a %s ran out of room, leaving off its unfinished end", job)
            Metrics.event("out of room")
            return drop_unfinished(text)
        return text

    @staticmethod
    def _trace(kind, prompt, data, took, json_answer):
        if not log.isEnabledFor(logs.TRACE):
            return
        answer = data.get("content", "") if isinstance(data, dict) else str(data or "")
        t = (data.get("timings") or {}) if isinstance(data, dict) else {}
        logs.trace(
            log,
            f"{kind} | {took:.1f}s | {int(t.get('prompt_n') or 0)} new prompt tokens | "
            f"{int(t.get('predicted_n') or 0)} written" + (" | json" if json_answer else ""),
            prompt=str(prompt),
            answer=answer or "(nothing)",
        )

    def _slow(self, took, data, kind):
        t = data.get("timings") or {} if isinstance(data, dict) else {}
        prompt_n, prompt_rate = int(t.get("prompt_n") or 0), float(t.get("prompt_per_second") or 0)
        made_n, made_rate = int(t.get("predicted_n") or 0), float(t.get("predicted_per_second") or 0)
        hint = ""
        if made_n and made_rate and made_rate < SLOW_TOKENS_PER_SEC:
            hint = (
                ": that's very slow generation. the GPU may be busy with something else, or out of VRAM (on windows "
                "the driver then quietly spills into system RAM): try a smaller -c, or close what else uses the GPU"
            )
        log.info(
            "a %s call took %.0fs (prompt %d tokens at %.0f/s, wrote %d at %.1f/s)%s",
            kind,
            took,
            prompt_n,
            prompt_rate,
            made_n,
            made_rate,
            hint,
        )

    def _failed(self, error, background=False, took=0.0, prompt_tokens=0):
        Metrics.event("model_timeout" if isinstance(error, TimeoutError) else "model_error")
        self.app.metrics.count("model failures")
        if background:
            log.info(
                "a background model call gave up after %.0fs (%s, prompt about %d tokens), she'll get to it later",
                took,
                type(error).__name__,
                prompt_tokens,
            )
            return
        if self.breaker.failed():
            log.warning(
                "llama-server failed %d times in a row (last: %r), pausing model calls for %ds",
                self.breaker.failures,
                error,
                self.cfg.LLM_PAUSE_SEC,
            )

    async def _post(self, payload):
        if self.openai:
            return await self._post_openai(payload)
        async with self.app.http.post(f"{self.url}/completion", json=payload) as r:
            body = (await r.text())[:300] if r.status == 400 else ""
            if body and ("lora" in payload or "id_slot" in payload) and REFUSED.search(body):
                log.warning("llama-server refused the lora/slot settings (%s), going without them", body.strip())
                self.info.lora, self.info.turns, self.info.slots = [], [], 1
                self.app.gpu.set_lanes(1)
                payload.pop("lora", None)
                payload.pop("id_slot", None)
                return await self._post(payload)
            if body:
                log.warning("llama-server said 400: %s", body.strip())
            r.raise_for_status()
            return await r.json()

    def _openai_body(self, payload):
        prompt = payload["prompt"]
        msgs = [dict(m) for m in getattr(prompt, "messages", None) or []]
        if not msgs:
            msgs = [{"role": "user", "content": prompt_format.scrub(prompt)}]
        prefill = getattr(prompt, "prefill", "")
        if prefill:
            msgs.append({"role": "assistant", "content": prefill})
        body = {
            "messages": msgs,
            "max_tokens": int(payload.get("n_predict") or self.cfg.MAX_TOKENS),
            "temperature": payload.get("temperature"),
            "top_p": payload.get("top_p"),
        }
        if payload.get("presence_penalty"):
            body["presence_penalty"] = payload["presence_penalty"]
        if self.info.model:
            body["model"] = self.info.model
        stops = [s for s in payload.get("stop") or [] if s not in self.fmt.stop][:OPENAI_STOPS]
        if stops:
            body["stop"] = stops
        if payload.get("json_schema") is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": payload["json_schema"]},
            }
        if payload.get("n_probs"):
            body.update(logprobs=True, top_logprobs=min(20, int(payload["n_probs"])))
        return {k: v for k, v in body.items() if v is not None}

    async def _post_openai(self, payload):
        async with self.app.http.post(
            f"{self.url}/v1/chat/completions", json=self._openai_body(payload), headers=self._headers()
        ) as r:
            if r.status >= 400:
                log.warning("%s said %d: %s", self.url, r.status, (await r.text())[:300].strip())
            r.raise_for_status()
            return from_openai(await r.json(content_type=None))

    async def helper(self, prompt, temperature=None, n_predict=None, json_schema=None):
        return await self.generate(prompt, temperature, n_predict, json_schema, helper=True)

    @property
    def has_turns_lora(self):
        return bool(self.info.turns and self.info.turn_tokens)

    async def turn_chance(self, prompt):
        if not self.has_turns_lora:
            return None
        data = await self.generate(
            prompt, 0.0, 1, helper=True, raw=True, turns=True, probs=TURN_PROBS, timeout=TURN_TIMEOUT_SEC
        )
        return speak_share(data, self.info.turn_tokens)

    async def _first_token(self, word):
        async with self.app.http.post(
            f"{self.url}/tokenize", json={"content": word}, timeout=aiohttp.ClientTimeout(total=5)
        ) as r:
            tokens = (await r.json(content_type=None)).get("tokens") or [] if r.status == 200 else []
        return int(tokens[0]) if tokens else None

    async def think(self, prompt, budget=800, chunk=None):
        chunk = chunk or budget
        thought, used = "", 0
        while used < budget:
            n = min(chunk, budget - used)
            data = await self.generate(
                prompt + thought, n_predict=n, helper=True, thinking=True, stop=["</think>"], raw=True
            )
            text = data.get("content", "") or ""
            thought += text
            used += int(data.get("tokens_predicted") or n)
            if "</think>" in thought or not text or not stopped_at_limit(data, n):
                break
        return thought.split("</think>")[0]

    async def _get_json(self, path):
        async with self.app.http.get(f"{self.url}{path}", timeout=aiohttp.ClientTimeout(total=5)) as r:
            return await r.json(content_type=None) if r.status == 200 else None

    async def _probe_openai(self):
        try:
            async with self.app.http.get(
                f"{self.url}/v1/models", headers=self._headers(), timeout=aiohttp.ClientTimeout(total=10)
            ) as r:
                data = await r.json(content_type=None) if r.status == 200 else {}
        except (aiohttp.ClientError, TimeoutError, ValueError):
            log.error("couldn't reach %s (LLM_API: openai), is the server running?", self.url)
            return
        ids = [str(m.get("id")) for m in (data or {}).get("data") or [] if isinstance(m, dict) and m.get("id")]
        wanted = str(self.cfg.LLM_MODEL or "").strip()
        if wanted and ids and wanted not in ids:
            log.warning("%s doesn't list LLM_MODEL %r (it has: %s)", self.url, wanted, ", ".join(ids[:8]))
        self.info.model = wanted or (ids[0] if ids else "")
        self.info.slots, self.info.lora, self.info.turns = 1, [], []
        self.app.gpu.set_lanes(1)
        self.info.n_ctx = int(self.cfg.LLM_CONTEXT or 0)
        self.app.vision.extra = {}
        self.info.checked = True
        log.info(
            "her model: %s through the openai-style api at %s. her loras, the turn lora, slot caching and thinking "
            "need llama-server, so they're off",
            self.info.model or "the server's default model",
            self.url,
        )

    async def _apply_template(self, messages, think=False):
        body = {"messages": messages, "chat_template_kwargs": thinking_switch(think)}
        async with self.app.http.post(
            f"{self.url}/apply-template", json=body, timeout=aiohttp.ClientTimeout(total=10)
        ) as r:
            if r.status != 200:
                raise template.TemplateError(f"/apply-template said {r.status}")
            return str((await r.json(content_type=None)).get("prompt") or "")

    async def _learn_format(self, props):
        try:
            pieces = await template.learn(self._apply_template, bos=str(props.get("bos_token") or ""))
        except (template.TemplateError, aiohttp.ClientError, TimeoutError, ValueError) as e:
            log.warning(
                "couldn't learn the chat template of the model on %s (%s), using the qwen format. set PROMPT_FORMAT "
                "in %s if her replies look off",
                self.url,
                e,
                self.cfg.paths.config.name,
            )
            return
        self.use_format(template.Template(pieces, self.fmt.placement))
        log.info(
            "prompt format: learned from the model's own chat template%s%s",
            ", it can think" if self.fmt.can_think else "",
            ", her notes go in with the last message (the template has no system messages mid chat)"
            if self.fmt.placement == "inline" and self.cfg.NOTES_PLACEMENT != "inline"
            else "",
        )

    async def probe(self):
        if self.openai:
            await self._probe_openai()
            return
        try:
            props = await self._get_json("/props") or {}
        except (aiohttp.ClientError, TimeoutError):
            log.error("couldn't reach %s, is llama-server running?", self.url)
            return
        self.info.slots = int(props.get("total_slots") or 1)
        self.app.gpu.set_lanes(self.info.slots)
        settings = props.get("default_generation_settings") or {}
        self.info.n_ctx = int(self.cfg.LLM_CONTEXT or 0) or int(settings.get("n_ctx") or props.get("n_ctx") or 0)
        if prompt_format.wants_auto(self.cfg):
            await self._learn_format(props)
        if self.info.n_ctx and self.info.n_ctx < SMALL_CTX:
            log.warning(
                "the model's context is %d tokens per slot: her memory notes and longer chats need more, start "
                "llama-server with -c %d or more (that's split between %d slot(s))",
                self.info.n_ctx,
                SMALL_CTX * 2 * self.info.slots,
                self.info.slots,
            )
        elif self.info.n_ctx:
            log.info("context: %d tokens per slot", self.info.n_ctx)
        self._check_template(str(props.get("chat_template") or ""))
        try:
            adapters = await self._get_json("/lora-adapters") or []
        except (aiohttp.ClientError, TimeoutError):
            adapters = []
        adapters = [a for a in adapters if isinstance(a, dict) and "id" in a]
        style = [a for a in adapters if not is_turns_lora(a.get("path"))]
        self.info.lora = [int(a["id"]) for a in style] if self.cfg.LORA_SCALE > 0 else []
        self.info.turns = [int(a["id"]) for a in adapters if is_turns_lora(a.get("path"))]
        self._check_style_lora(style)
        if self.info.turns:
            await self._turn_tokens()
        self.app.vision.extra = self.vision_extra()
        self.info.checked = True
        names = ", ".join(lora_label(str(a.get("path", "?"))) for a in style)
        log.info(
            "%s format, %d slot(s)%s | %s",
            self.fmt.label,
            self.info.slots,
            " (chat and helper jobs cache separately)" if self.info.slots >= 2 else "",
            f"lora {names}: her replies at {self.cfg.LORA_SCALE}, helper jobs on the plain model"
            if self.info.lora
            else "no separate lora (merged model): helper jobs use her model too",
        )

    def _check_style_lora(self, style):
        wanted = self.cfg.paths.get("llm_lora")
        if style or not wanted or self.cfg.LORA_SCALE <= 0 or not Path(str(wanted)).is_file():
            return
        log.warning(
            "her style lora %s is set in paths.yaml but llama-server didn't load it, so she writes without it. "
            "give every lora in one --lora, comma separated (newer llama-server keeps only the last of several --lora)",
            Path(str(wanted)).name,
        )

    async def _turn_tokens(self):
        try:
            ids = [await self._first_token(word) for word in turn_answers()]
        except (aiohttp.ClientError, TimeoutError, ValueError):
            ids = [None, None]
        if None in ids or ids[0] == ids[1]:
            log.warning("the turn lora is loaded but its answer words can't be told apart by token, not using it")
            self.info.turn_tokens = ()
            return
        self.info.turn_tokens = tuple(zip(ids, turn_answers(), strict=True))
        log.info("turn lora loaded: it decides when she joins in (answers %s)", " / ".join(turn_answers()))

    def vision_extra(self):
        every = self.info.lora + self.info.turns
        extra = {"lora": [{"id": i, "scale": 0.0} for i in every]} if every else {}
        if self.info.slots >= 2:
            extra["id_slot"] = self.slot_for(helper=True)
        if self.qwen or self.fmt.can_think:
            extra["chat_template_kwargs"] = thinking_switch(False)
        return extra

    def _check_template(self, text):
        if not text or prompt_format.wants_auto(self.cfg):
            return
        if "Reasoning effort is set to" in text:
            found = "qwen4"
        elif "<|im_start|>" in text:
            found = "qwen"
        elif "[SYSTEM_PROMPT]" in text:
            found = "v7"
        elif "[INST]" in text:
            found = "v3"
        else:
            return
        if found != self.fmt.name and (found in prompt_format.CHATML or self.qwen):
            log.warning(
                "the model on %s looks like it uses the %s format but PROMPT_FORMAT is %r, set PROMPT_FORMAT: %r "
                "in %s if you switched models",
                self.url,
                found,
                self.fmt.name,
                found,
                self.cfg.paths.config.name,
            )

    async def health(self):
        path = "/v1/models" if self.openai else "/health"
        try:
            async with self.app.http.get(f"{self.url}{path}", headers=self._headers()) as r:
                return r.status, await r.text()
        except aiohttp.ClientError:
            return None, ""
