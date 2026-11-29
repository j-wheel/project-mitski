import json

import numpy as np

from mitski.chat.gate import FEATURES, LINES, GateModel, render, structure
from training import turn_gate
from training.turn_data import build, points


def test_the_chat_is_rendered_with_only_her_and_them():
    lines = [("them", "a"), ("you", "b"), ("them", "c")]
    assert render(lines) == "them: a\nyou: b\nthem: c"
    assert render([("them", str(i)) for i in range(10)]).count("\n") == LINES - 1


def test_structure_reads_what_happened_last():
    f = dict(zip(FEATURES, structure([("you", "hey"), ("them", "mitski are u coming?")], ["mitski"]), strict=True))
    assert f["named_last"] == 1 and f["she_spoke_last"] == 1 and f["question_last"] == 1
    f = dict(zip(FEATURES, structure([("them", "lol"), ("them", "i was gonna say but")], ["mitski"]), strict=True))
    assert f["named_last"] == 0 and f["she_spoke_recently"] == 0 and f["unfinished_last"] == 1


def test_a_structure_only_gate_needs_no_embedding():
    model = GateModel(
        {
            "w": [5.0] + [0.0] * (len(FEATURES) - 1),
            "b": -2.0,
            "mean": [0.0] * len(FEATURES),
            "std": [1.0] * len(FEATURES),
            "threshold": 0.5,
            "dims": 0,
        }
    )
    assert not model.reads_chat
    named = structure([("them", "mitski?")], ["mitski"])
    other = structure([("them", "lol")], ["mitski"])
    assert model.chance([], named) > 0.9 and model.chance([], other) < 0.2


def test_a_gate_reading_the_chat_wants_the_vector_too():
    n = 3 + len(FEATURES)
    model = GateModel({"w": [1.0] * n, "b": 0.0, "mean": [0.0] * n, "std": [1.0] * n, "threshold": 0.5, "dims": 3})
    assert model.reads_chat and model.chance([0.1, 0.2], [0.0] * len(FEATURES)) is None
    assert model.chance([0.1, 0.2, 0.3], [0.0] * len(FEATURES)) is not None


def test_her_history_becomes_speak_and_stay_quiet_points():
    record = {
        "id": "1",
        "context": [
            {"speaker": "other", "content": "anyone up"},
            {"speaker": "other", "content": "mitski is so funny"},
            {"speaker": "target", "content": "HEY"},
            {"speaker": "other", "content": "lol"},
        ],
        "content": "what",
    }
    got = points(record, ["mitski"])
    # after "anyone up" someone else spoke, after "mitski is so funny" she did, after "lol" she did again
    assert [(p["speak"], p["role"]) for p in got] == [(False, "bystander"), (True, "named"), (True, "involved")]
    quiet = points(
        {
            "id": "3",
            "context": [{"speaker": "other", "content": "mitski is weird"}, {"speaker": "other", "content": "ya"}],
            "content": "hey",
        },
        ["mitski"],
    )
    assert quiet[0]["role"] == "mentioned" and not quiet[0]["speak"]
    assert got[0]["chat"] == [["them", "anyone up"]]
    built = build([record, dict(record, id="2")], ["mitski"])
    assert len(built) == 3 and {p["split"] for p in built} <= {"train", "test"}


def test_the_trainer_learns_a_pattern_and_picks_a_threshold():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 4))
    y = (x[:, 0] + 0.3 * rng.normal(size=400) > 0.5).astype(float)
    mean, std, (score, _l2, w, b, threshold) = turn_gate.fit(x[:300], y[:300], x[300:], y[300:])
    p = turn_gate.predict((x[300:] - mean) / std, w, b)
    s = turn_gate.scores(p, y[300:], threshold)
    assert score > 0.8 and s["balanced"] > 0.8 and 0 < threshold < 1
    assert s["false_per_100"] < 20
    json.dumps({"w": [float(v) for v in w]})


def test_scores_count_false_interruptions():
    s = turn_gate.scores(np.array([0.9, 0.9, 0.1, 0.1]), np.array([1.0, 0.0, 0.0, 1.0]), 0.5)
    assert s["false_per_100"] == 25 and s["speak_precision"] == 0.5 and s["balanced"] == 0.5
