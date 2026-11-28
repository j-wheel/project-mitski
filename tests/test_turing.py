import io
import json
import random

from evals import turing
from mitski.llm.client import LlamaClient


def pairs_like(real, fake, n=120, seed=0):
    rng = random.Random(seed)
    return [{"id": str(i), "real": rng.choice(real), "fake": rng.choice(fake)} for i in range(n)]


HER = ["lmaooo", "WAIT WHAT", "nah", "omg yes", "im so tired", "who said that", "LMAO", "bro", "ya", "hmm idk"]
ASSISTANT = [
    "That sounds like a lot of fun!",
    "I'm doing well, thanks for asking.",
    "Honestly, I think that's a great idea.",
    "Haha, that's hilarious!",
    "Sure, I'd love to help with that.",
]


def test_an_obvious_bot_is_easy_to_tell_apart():
    m = turing.evaluate(pairs_like(HER, ASSISTANT))
    assert m["accuracy"] > 0.9 and m["pairwise"] > 0.9
    assert any("capital" in t[0] or "'" in t[0] or "!" in t[0] for t in m["fake_tells"])


def test_the_same_kind_of_messages_cant_be_told_apart():
    m = turing.evaluate(pairs_like(HER, HER, n=300))
    assert 0.35 <= m["accuracy"] <= 0.65
    assert turing.verdict(m["accuracy"], m["floor"]) == "it can barely tell her apart from the real thing"


def test_the_floor_is_how_well_it_tells_her_real_messages_from_each_other():
    m = turing.evaluate(pairs_like(HER, ASSISTANT))
    assert 0.3 <= m["floor"] <= 0.7 and m["accuracy"] - m["floor"] > 0.25
    assert turing.verdict(0.62, 0.58) == "it can barely tell her apart from the real thing"
    assert turing.verdict(0.95, 0.55) == "she's easy to tell apart"


def test_copies_and_features_are_counted():
    pairs = [{"id": "1", "real": "Ok.", "fake": "ok."}] + pairs_like(HER, HER, n=20)
    m = turing.evaluate(pairs)
    assert m["copies"] >= 1
    names = {name for name, _, _ in m["features"]}
    assert "ends with a period" in names and "has a CAPS word" in names


def test_the_report_says_what_gives_her_away():
    m = turing.evaluate(pairs_like(HER, ASSISTANT))
    out = io.StringIO()
    turing.report(m, out, old={"accuracy": 0.95, "pairwise": 0.97})
    text = out.getvalue()
    assert "easy to tell apart" in text and "what gives her model away" in text
    assert "compared with before" in text


def test_settings_can_be_tried_from_the_command_line():
    got = turing.parse_overrides(["PRESENCE_PENALTY=0", "dry_multiplier=0.8", "LOWERCASE=true"])
    assert got == {"PRESENCE_PENALTY": 0, "DRY_MULTIPLIER": 0.8, "LOWERCASE": True}
    for bad in (["NOT_AN_OPTION=1"], ["PRESENCE_PENALTY"]):
        try:
            turing.parse_overrides(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad} should be refused")


def test_items_are_her_replies_with_what_came_before(tmp_path):
    rows = [
        {
            "messages": [
                {"role": "system", "content": "SYS"},
                {"role": "user", "content": "anna: hi"},
                {"role": "assistant", "content": "heyy"},
                {"role": "user", "content": "anna: how r u"},
                {"role": "assistant", "content": "good hbu"},
            ],
            "notes": "NOTES",
            "learn": [1],
        }
    ]
    path = tmp_path / "val.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    [item] = turing.items_from(path)
    assert item["real"] == "good hbu" and item["system"] == "SYS" and item["notes"] == "NOTES"
    assert item["turns"][-1] == ["user", "anna: how r u"] and len(item["turns"]) == 3


async def test_replies_are_written_with_her_settings_and_typed_like_her(monkeypatch):
    prompts = []

    async def probe(self):
        self.info.checked = True

    async def generate(self, prompt, *args, **kwargs):
        prompts.append(prompt)
        return "I'm SO tired."

    monkeypatch.setattr(LlamaClient, "probe", probe)
    monkeypatch.setattr(LlamaClient, "generate", generate)
    items = [{"id": "1", "system": "you're mitski", "turns": [["user", "anna: u ok?"]], "notes": None, "real": "ya"}]
    base = {"PERSONA": "x", "LOWERCASE": True, "NO_APOSTROPHES": 1, "STRIP_PERIODS": True}
    [pair] = await turing.generate(items, "http://127.0.0.1:1", base=base, progress=io.StringIO())
    assert "you're mitski" in prompts[0] and "anna: u ok?" in prompts[0]
    assert pair["fake"] == "im SO tired" and pair["real"] == "ya"
    [raw] = await turing.generate(items, "http://127.0.0.1:1", raw=True, base=base, progress=io.StringIO())
    assert raw["fake"] == "I'm SO tired."


async def test_a_broken_reply_is_written_again_like_the_bot_would(monkeypatch):
    drafts = iter(["lol lol lol lol lol lol lol lol", "nah im good"])

    async def probe(self):
        self.info.checked = True

    async def generate(self, prompt, *args, **kwargs):
        return next(drafts)

    monkeypatch.setattr(LlamaClient, "probe", probe)
    monkeypatch.setattr(LlamaClient, "generate", generate)
    items = [{"id": "1", "system": "x", "turns": [["user", "anna: u ok?"]], "notes": None, "real": "ya"}]
    [pair] = await turing.generate(items, "http://127.0.0.1:1", base={"PERSONA": "x"}, progress=io.StringIO())
    assert pair["fake"] == "nah im good"
