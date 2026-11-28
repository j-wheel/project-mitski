import pytest

from evals.replay import HERE, Case, check, her_typing, load_cases, run


def test_live_runs_check_what_makes_sense_with_her_real_model():
    case = Case.from_json({"name": "x", "turns": [], "expect": {"contains": ["tired"]}, "expect_live": {"reply": True}})
    assert case.expected(live=None) == {"contains": ["tired"]}
    assert case.expected(live="http://x") == {"reply": True}
    plain = Case.from_json({"name": "y", "turns": [], "expect": {"reply": True}})
    assert plain.expected(live="http://x") == {"reply": True}


def test_a_case_can_say_she_likes_someone(paths):
    from evals.replay import prepare
    from mitski.testing.world import build_world

    world = build_world(paths).script()
    prepare(world, {"likes": {"anna": 70}})
    assert world.app.feelings.like_of(world.people["anna"]) >= 60
    assert world.app.feelings.like_of(world.people["bob"]) == 0


def test_her_typing_comes_from_her_config(tmp_path):
    path = tmp_path / "mitski.yaml"
    path.write_text("SLANG: 0.2\nNO_APOSTROPHES: 0.6\nTYPO_CHANCE: 0.04\nPERSONA: x\nMAX_LINES: 5\n", encoding="utf-8")
    assert her_typing(path) == {"SLANG": 0.2, "NO_APOSTROPHES": 0.6, "MAX_LINES": 5}
    assert her_typing(path, typos=True)["TYPO_CHANCE"] == 0.04


async def test_scripted_cases_pass():
    results = await run(load_cases(sorted((HERE / "cases").glob("*.jsonl"))), live=None)
    failed = [(r.case.name, r.failures) for r in results if not r.passed]
    assert results and not failed, failed


@pytest.mark.parametrize(
    ("expect", "sent", "problems"),
    [
        ({"reply": True}, [], 1),
        ({"silent": True}, ["hi"], 1),
        ({"contains": ["Hi"], "not_contains": ["assist"]}, ["hi there"], 0),
        ({"matches": [r"\bu\?$"]}, ["and u?"], 0),
        ({"max_messages": 1}, ["a", "b"], 1),
    ],
)
def test_check(expect, sent, problems):
    assert len(check(expect, sent)) == problems
