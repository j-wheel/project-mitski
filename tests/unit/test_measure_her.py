import importlib.util
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools" / "measure_her.py"
spec = importlib.util.spec_from_file_location("measure_her", TOOL)
measure_her = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure_her)

START = datetime(2026, 9, 1, 20, 0, tzinfo=UTC)


def row(n, seconds, content, after_her=False, channel="general"):
    return {
        "id": str(n),
        "timestamp": (START + timedelta(seconds=seconds)).isoformat(),
        "guild_id": "1",
        "channel": channel,
        "content": content,
        "context": [{"speaker": "other", "content": "hey"}]
        + ([{"speaker": "target", "content": "x"}] if after_her else []),
    }


def write(tmp_path, rows):
    path = tmp_path / "messages.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def test_messages_in_a_row_make_one_reply_and_give_her_typing_speed(tmp_path):
    rows = [
        row(1, 0, "omg"),
        row(2, 4.5, "that was so good", after_her=True),
        row(3, 8.5, "i cant believe it", after_her=True),
        row(4, 600, "anyway"),
        row(5, 700, "back", channel="other"),
    ]
    m = measure_her.measure(measure_her.load(write(tmp_path, rows)))
    assert m["messages"] == 5 and m["replies"] == 3
    assert m["burst_sizes"][3] == 1 and m["burst_sizes"][1] == 2
    assert 3.5 <= m["typing_cps"] <= 4.6
    assert m["no_apostrophes"] == 1.0


def test_someone_talking_in_between_breaks_a_reply(tmp_path):
    rows = [row(1, 0, "lol"), row(2, 5, "wait what")]
    m = measure_her.measure(measure_her.load(write(tmp_path, rows)))
    assert m["replies"] == 2


def test_style_shares():
    rows = [
        {"content": c, "at": START + timedelta(minutes=i * 5), "channel": "c", "context": []}
        for i, c in enumerate(["u coming?", "you there", "soooo", "OMG", "Hello there", "ok.", "i'm here", "im here"])
    ]
    m = measure_her.measure(rows)
    assert m["slang"] == 0.5
    assert m["stretch"] == 1 / 8
    assert m["period_end"] == 1 / 8
    assert m["lowercase"] == 7 / 8
    assert m["no_apostrophes"] == 0.5


def test_the_report_suggests_values_and_flags_odd_ones(tmp_path):
    rows = [row(i, i * 3600, "hii", channel=f"c{i}") for i in range(30)]
    m = measure_her.measure(measure_her.load(write(tmp_path, rows)))
    out = io.StringIO()
    measure_her.report(m, {"SLANG": 45, "ROUTINE_SLEEP": ["02:00", "02:01"], "MAX_LINES": 2}, out)
    text = out.getvalue()
    assert "SLANG is 45" in text and "barely any sleep" in text
    assert "MAX_LINES: 2   (now 2)\n" in text
    assert "TYPING_CPS" not in text.split("suggested")[1]


def test_the_quietest_hours_wrap_past_midnight():
    hours = {h: 10 for h in range(24)}
    for h in (22, 23, 0, 1, 2, 3, 4, 5):
        hours[h] = 0
    assert measure_her.quietest(hours) == ("22:00", "06:00")
