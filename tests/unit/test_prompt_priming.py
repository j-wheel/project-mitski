import asyncio

import pytest

from mitski.core.metrics import Metrics
from mitski.llm.client import LlamaClient
from mitski.llm.gpu import GpuLock
from mitski.llm.prompt_format import Format

TURNS = [
    ["user", "anna: hi"],
    ["assistant", "heyy"],
    ["user", "anna: what are you up to"],
    ["assistant", "nothing much hbu"],
    ["user", "anna: same, bored"],
]


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.gpu = GpuLock(quiet=0)
        self.metrics = Metrics()


@pytest.mark.parametrize("name", ["qwen", "v7", "v3"])
@pytest.mark.parametrize("placement", ["end", "inline", "after"])
def test_the_stable_start_is_everything_in_front_of_the_notes(name, placement):
    fmt = Format(name, placement)
    full = fmt.chat("you are her", TURNS, "it's 3pm, anna likes cats")
    other = fmt.chat("you are her", TURNS, "it's 4pm, she's tired")
    start = fmt.stable_start("you are her", TURNS, "it's 3pm, anna likes cats")
    assert start and full.startswith(start) and other.startswith(start)
    assert "nothing much hbu" in start and "same, bored" not in start and "3pm" not in start


def test_there_is_no_stable_start_without_notes_or_with_notes_up_top():
    assert Format("qwen", "end").stable_start("you are her", TURNS, None) == ""
    assert Format("qwen", "start").stable_start("you are her", TURNS, "notes") == ""


def test_a_reply_sends_the_start_of_its_prompt_ahead_and_counts_both(make_cfg):
    client = LlamaClient(App(make_cfg()))
    sent = []

    async def post(payload):
        sent.append(payload)
        if payload["n_predict"] == 0:
            return {"content": "", "timings": {"prompt_n": 300, "cache_n": 1700}}
        return {"content": "ok", "timings": {"prompt_n": 400, "cache_n": 2000, "predicted_n": 5}}

    client._post = post
    stable = "persona and older messages " * 200
    prompt = stable + "her notes and the newest message"
    assert asyncio.run(client.generate(prompt, stable=stable)) == "ok"
    assert [p["n_predict"] for p in sent] == [0, client.cfg.MAX_TOKENS]
    assert sent[0]["prompt"] == stable and sent[1]["prompt"] == prompt
    assert client.cache_stats == {"calls": 1, "prompt": 700, "cached": 1700}
    assert client.gpu_use.jobs["reply"]["new"] == 700


def test_short_or_mismatched_starts_are_not_sent_ahead(make_cfg):
    client = LlamaClient(App(make_cfg()))
    sent = []

    async def post(payload):
        sent.append(payload["n_predict"])
        return {"content": "ok"}

    client._post = post
    asyncio.run(client.generate("short start, then notes", stable="short start"))
    asyncio.run(client.generate("x" * 4000 + " notes", stable="y" * 4000))
    assert sent == [client.cfg.MAX_TOKENS, client.cfg.MAX_TOKENS]


def test_a_failed_send_ahead_still_gets_the_reply(make_cfg):
    client = LlamaClient(App(make_cfg()))

    async def post(payload):
        if payload["n_predict"] == 0:
            raise TimeoutError
        return {"content": "ok", "timings": {"prompt_n": 2000, "cache_n": 0}}

    client._post = post
    stable = "persona " * 400
    assert asyncio.run(client.generate(stable + "notes", stable=stable)) == "ok"
    assert client.cache_stats["prompt"] == 2000
