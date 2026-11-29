import asyncio

from mitski.core.metrics import Metrics
from mitski.llm import gpu
from mitski.llm.client import GpuUse, LlamaClient
from mitski.llm.gpu import GpuLock


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        self.gpu = GpuLock(quiet=0)
        self.metrics = Metrics()


def answer(delay, prompt_n=100, out_n=10):
    async def post(payload):
        await asyncio.sleep(delay)
        return {"content": "ok", "timings": {"prompt_n": prompt_n, "predicted_n": out_n}}

    return post


def test_calls_are_counted_under_the_job_that_made_them(make_cfg):
    client = LlamaClient(App(make_cfg()))
    client._post = answer(0)

    @gpu.as_job("memory notes")
    async def notes():
        return await client.generate("p", helper=True)

    async def go():
        await notes()
        await client.generate("p")
        await client.generate("p", helper=True)

    asyncio.run(go())
    jobs = client.gpu_use.jobs
    assert set(jobs) == {"memory notes", "reply", "helper"}
    assert jobs["memory notes"]["calls"] == 1 and jobs["memory notes"]["new"] == 100
    assert gpu.JOB.get() == ""


def test_a_reply_stuck_behind_a_long_job_says_which(make_cfg):
    client = LlamaClient(App(make_cfg()))
    client._post = answer(0.3)

    @gpu.as_job("memory notes")
    async def notes():
        return await client.generate("p", helper=True)

    async def go():
        first = asyncio.ensure_future(notes())
        await asyncio.sleep(0.05)
        client._post = answer(0)
        await client.generate("p")
        await first

    import mitski.llm.client as module

    old = module.WAITED_SEC
    module.WAITED_SEC = 0.1
    try:
        asyncio.run(go())
    finally:
        module.WAITED_SEC = old
    use = client.gpu_use
    assert use.jobs["reply"]["wait"] >= 0.2
    assert use.behind["memory notes"][0] == 1
    text = "\n".join(use.report())
    assert "memory notes 1×" in text and "most gpu time first" in text
    assert client.app.gpu.holder_job == ""


def test_the_report_marks_jobs_that_wait_on_purpose():
    use = GpuUse()
    use.add("practice", 20.0, 5.0, {}, background=True, behind="reply")
    use.add("reply", 0.0, 2.0, {"timings": {"prompt_n": 3000, "predicted_n": 40}})
    text = "\n".join(use.report())
    assert "practice: 1 calls" in text and "on purpose" in text
    assert "reply: 1 calls" in text and "3000 new tokens in, 40 out" in text
    assert "stuck behind" not in text
    assert GpuUse().report() == ["gpu: no model calls yet"]
