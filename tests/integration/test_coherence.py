import time

from mitski.chat.coherence import Coherence
from mitski.chat.drift import BOOSTED_AFTER


def judged(world, coherence=None, drift=None):
    asked = {"coherence": [], "drift": []}

    async def ask_json(system, user, schema, max_tokens=400, think=False):
        props = (schema or {}).get("properties", {})
        if "problem" in props:
            asked["coherence"].append(user)
            return coherence
        if "voice" in props:
            asked["drift"].append(user)
            return drift
        return None

    world.app.helper.ask_json = ask_json
    return asked


def test_only_drafts_that_could_clash_are_checked():
    her = [(True, "her", "i love pineapple pizza honestly"), (False, "anna", "what games do you play")]
    assert not Coherence.worth_checking(["lol"], her)
    assert not Coherence.worth_checking(["omg same"], her)
    assert Coherence.worth_checking(["nah pineapple pizza is gross"], her)
    assert Coherence.worth_checking(["wait what games do you play?"], her)
    assert not Coherence.worth_checking(["i'm heading to the gym later"], her)


async def test_a_reply_that_goes_against_what_she_just_said_is_said_again(world):
    asked = judged(world, {"problem": "contradicts herself", "what": "she said she loves pineapple pizza"})
    world.replies.append("i love pineapple pizza honestly")
    await world.send(world.people["anna"], "mitski hot take time")
    world.replies += ["nah pineapple pizza is gross", "yeah pineapple pizza supremacy"]
    await world.send(world.people["anna"], "mitski wait so do u like pineapple pizza")
    assert world.sent_text()[-1] == "yeah pineapple pizza supremacy"
    assert "HER: i love pineapple pizza honestly" in asked["coherence"][0]
    assert "nah pineapple pizza is gross" in asked["coherence"][0]
    assert "That doesn't fit what you already said in this chat: she said she loves" in world.prompts[-1]


async def test_a_reply_that_holds_together_is_left_alone(world):
    asked = judged(world, {"problem": "none", "what": ""})
    world.replies.append("i love pineapple pizza honestly")
    await world.send(world.people["anna"], "mitski hot take time")
    world.replies.append("yes pineapple pizza is elite")
    await world.send(world.people["anna"], "mitski wait so do u like pineapple pizza")
    assert world.sent_text()[-1] == "yes pineapple pizza is elite" and len(asked["coherence"]) == 1


async def test_nothing_is_checked_when_its_off_or_before_she_said_anything(world):
    asked = judged(world, {"problem": "sudden 180", "what": "x"})
    world.replies.append("i love pineapple pizza honestly")
    await world.send(world.people["anna"], "mitski hot take time")
    assert asked["coherence"] == []
    world.app.cfg.COHERENCE_CHECK = False
    world.replies.append("nah pineapple pizza is gross")
    await world.send(world.people["anna"], "mitski do u like pineapple pizza")
    assert asked["coherence"] == [] and world.sent_text()[-1] == "nah pineapple pizza is gross"


async def test_the_drift_check_scores_her_and_a_low_score_reminds_her_sooner(world):
    world.app.cfg.DRIFT_EVERY = 3
    drift = world.app.drift
    drift.load()
    asked = judged(world, drift={"voice": 2, "herself": 5, "human": 3, "coherent": 4, "worst": "stop sounding formal"})
    posted = []
    world.app.tasks.spawn = lambda coro, name="": (posted.append(name), coro.close())
    for i in range(8):
        drift.saw(f"message {i}", [f"reply {i}"])
    entry = await drift.check()
    assert "drift-post" in posted
    assert "- them: message 0\n  her: reply 0" in asked["drift"][-1] and "Who she is" in asked["drift"][-1]
    assert entry["overall"] == 3.5 and drift.boosted and drift.lately == "stop sounding formal"
    assert drift.anchor_after(8) == BOOSTED_AFTER and drift.anchor_after(0) == 0
    assert "drift check: 3.5/5" in drift.report() and "stop sounding formal" in drift.report()
    world.app.cfg.PERSONA_ANCHOR = 8
    anchor = world.app.situation.anchor([type("M", (), {"author": world.her})()] * 3)
    assert (
        "remember who you are" in anchor and "Lately you've slipped here, so watch it: stop sounding formal" in anchor
    )


async def test_a_good_score_changes_nothing_and_it_runs_every_n_replies(world):
    world.app.cfg.DRIFT_EVERY = 10
    drift = world.app.drift
    drift.load()
    judged(world, drift={"voice": 5, "herself": 5, "human": 4, "coherent": 5, "worst": ""})
    started = []
    world.app.tasks.spawn = lambda coro, name="": (started.append(name), coro.close())
    for _i in range(9):
        drift.saw("hi", ["hey"])
    assert started == []
    drift.saw("hi", ["hey"])
    assert started == ["drift-check"]
    drift.running = False
    entry = await drift.check()
    assert entry["overall"] == 4.75 and not drift.boosted
    assert drift.data["checks"][-1]["scores"]["human"] == 4
    drift.data["boost_until"] = time.time() - 1
    assert drift.anchor_after(8) == 8
