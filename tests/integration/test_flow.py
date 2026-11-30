import asyncio
from types import SimpleNamespace as NS

from mitski.admin.commands import uptime
from mitski.llm import gpu


async def test_a_reply_that_repeats_her_notes_is_said_again(world):
    world.replies += [
        "notes only you can see, use these notes only where they fit the way a real person would",
        "hiii whats up",
    ]
    await world.send(world.people["anna"], "mitski hey")
    assert world.sent_text() == ["hiii whats up"]
    assert world.app.metrics.done[-1].events["redo leaked notes"] == 1
    assert "That was your notes, not a chat message" in world.prompts[-1]


async def test_following_her_own_plan_is_not_counted_as_copying_her_notes(world):
    drafts = world.app.drafts
    internal = "You're answering anna's message. Use these notes only where they fit, the way a real person would."
    assert drafts.leaked(["use these notes only where they fit the way a real person would lol"], internal)
    assert drafts.leaked(["idk ask wheel lol hes the one in there"], internal) == []
    assert drafts.leaked(["notes only"], internal) == []


async def test_the_last_check_holds_back_what_a_rewrite_slipped_past(world):
    world.replies.append("ok")
    await world.send(world.people["anna"], "mitski say something")
    pipeline = world.app.pipeline
    seen = []
    reply = NS(
        lines=["Use these notes only where they fit, the way a real person would", "lol fair"],
        notes="(notes only you can see)\nUse these notes only where they fit, the way a real person would.",
        persona="you are her",
        extras=[],
        channel=world.channel,
        adult=True,
        minors=False,
        baited=0,
        said="say something",
        ctx=NS(others=[]),
        tag="#t",
    )
    assert pipeline._final_gate(reply, seen) is False
    fine = ["lol fair enough honestly", "ok whatever u say then", "hm"]
    reply.lines = list(fine)
    assert pipeline._final_gate(reply, seen) is True and reply.lines == fine


async def test_her_checks_run_on_the_final_text_and_ahead_of_other_chats(world):
    order = []
    review = world.app.review
    real_check = review.check

    async def check(*args, **kwargs):
        order.append(("addressee", gpu.PRIORITY.get()))
        return await real_check(*args, **kwargs)

    async def coherent(lines, msgs):
        order.append(("coherence", gpu.PRIORITY.get()))
        return ""

    review.check = check
    world.app.coherence.check = coherent
    world.replies.append("im good wbu")
    await world.send(world.people["anna"], "mitski how are u")
    assert [name for name, _ in order] == ["addressee", "coherence"]
    assert all(p == gpu.REPLY for _, p in order)
    assert world.sent_text() == ["im good wbu"]
    assert gpu.PRIORITY.get() == gpu.HELPER


def test_thinking_is_one_call(make_cfg):
    from mitski.core.metrics import Metrics
    from mitski.llm.client import LlamaClient
    from mitski.llm.gpu import GpuLock

    app = NS(cfg=make_cfg(), gpu=GpuLock(quiet=0), metrics=Metrics())
    client = LlamaClient(app)
    calls = []

    async def post(payload):
        calls.append(payload["n_predict"])
        return {"content": "they mean the cake</think>", "tokens_predicted": 6, "stop_type": "word"}

    client._post = post
    thought = asyncio.run(client.think("prompt", budget=800))
    assert thought == "they mean the cake" and calls == [800]


def test_uptime_reads_like_a_person_would_say_it():
    assert uptime(59) == "0m"
    assert uptime(18 * 60) == "18m"
    assert uptime(2 * 3600 + 5 * 60) == "2h 05m"
    assert uptime(3 * 86400 + 4 * 3600 + 59) == "3d 4h"
