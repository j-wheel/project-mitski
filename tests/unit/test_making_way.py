import asyncio

import mitski.llm.client as module
from mitski.core.metrics import Metrics
from mitski.llm import gpu
from mitski.llm.client import LlamaClient
from mitski.llm.gpu import GpuLock


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.gpu = GpuLock(quiet=0)
        self.metrics = Metrics()


def server(log, slow=1.0):
    async def post(payload):
        log.append(("start", payload["prompt"]))
        try:
            await asyncio.sleep(slow if payload["prompt"] == "notes" else 0.01)
        except asyncio.CancelledError:
            log.append(("dropped", payload["prompt"]))
            raise
        log.append(("done", payload["prompt"]))
        return {"content": payload["prompt"], "timings": {"prompt_n": 10, "predicted_n": 1}}

    return post


@gpu.as_job("memory notes")
async def notes(client):
    gpu.background()
    return await client.generate("notes", helper=True)


def test_a_reply_stops_background_work_and_it_goes_again_after(make_cfg):
    client = LlamaClient(App(make_cfg()))
    log = []
    client._post = server(log, slow=0.4)

    async def go():
        first = asyncio.ensure_future(notes(client))
        await asyncio.sleep(0.05)
        t = asyncio.get_running_loop().time()
        assert await client.generate("reply") == "reply"
        waited = asyncio.get_running_loop().time() - t
        assert await first == "notes"
        return waited

    assert asyncio.run(go()) < 0.2
    assert log == [
        ("start", "notes"),
        ("dropped", "notes"),
        ("start", "reply"),
        ("done", "reply"),
        ("start", "notes"),
        ("done", "notes"),
    ]
    jobs = client.gpu_use.jobs
    assert jobs["memory notes"]["dropped"] == 1 and jobs["memory notes"]["calls"] == 1
    assert "stopped 1× for a reply" in "\n".join(client.gpu_use.report())
    assert client.app.gpu.holder_job == "" and not client.app.gpu.locked()


def test_it_is_let_finish_after_being_stopped_a_few_times(make_cfg, monkeypatch):
    monkeypatch.setattr(module, "DROP_MAX", 1)
    client = LlamaClient(App(make_cfg()))
    log = []
    client._post = server(log, slow=0.2)

    async def go():
        first = asyncio.ensure_future(notes(client))
        await asyncio.sleep(0.05)
        await client.generate("reply")
        await asyncio.sleep(0.05)
        await client.generate("reply")
        await first

    asyncio.run(go())
    assert [e for e in log if e[1] == "notes"] == [
        ("start", "notes"),
        ("dropped", "notes"),
        ("start", "notes"),
        ("done", "notes"),
    ]


def test_helper_calls_for_replies_are_never_stopped(make_cfg):
    client = LlamaClient(App(make_cfg()))
    log = []
    client._post = server(log, slow=0.2)

    @gpu.as_job("planner")
    async def planner():
        return await client.generate("notes", helper=True)

    async def go():
        first = asyncio.ensure_future(planner())
        await asyncio.sleep(0.05)
        await client.generate("reply")
        await first

    asyncio.run(go())
    assert ("dropped", "notes") not in log
    assert log.index(("done", "notes")) < log.index(("start", "reply"))


def test_her_reading_along_doesnt_stop_background_work(make_cfg):
    client = LlamaClient(App(make_cfg()))
    log = []
    client._post = server(log, slow=0.2)

    @gpu.as_job("thoughts")
    async def thought():
        return await client.generate("thinking", helper=True)

    async def go():
        first = asyncio.ensure_future(notes(client))
        await asyncio.sleep(0.05)
        await thought()
        await first

    asyncio.run(go())
    assert ("dropped", "notes") not in log
    assert log.index(("done", "notes")) < log.index(("start", "thinking"))
    assert "memory notes" not in client.gpu_use.jobs or not client.gpu_use.jobs["memory notes"]["dropped"]
