import json
import re

import pytest

from training import script_lines as sl

RULES = {
    "her_name": "Beatrice",
    "addressee": "(?:Ushiromiya\\s+)?Battl(e+)r+(?:-san)?",
    "drop_names": ["Kinzo"],
    "drop_phrases": ["epitaph"],
    "her_markers": ["\\*cackle\\*", "\\bHoh\\b"],
    "always_her": ["\\bI am (?:the )?(?:[\\w,-]+ )*Beatrice"],
    "not_her_markers": ["\\bBeato\\b", "[,!?.]\\s*Beatrice\\s*[.!?]*$"],
}


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / "lines.yaml"
    path.write_text(json.dumps(RULES), encoding="utf-8")
    return sl.load_rules(str(path))


def test_quoted_speeches_become_blocks_and_a_missing_close_quote_doesnt_swallow_the_next():
    text = '"Hoh.\nHow amusing."\n\n!s1"Come, Battler.\nShow me\n\n"Next one."\n`A letter.\'\n\nAah, a thought.\n'
    blocks = sl.quoted_blocks(text)
    assert blocks[0] == ("said", ["Hoh.", "How amusing."])
    assert blocks[1] == ("said", ["Come, Battler.", "Show me"])
    assert blocks[2] == ("said", ["Next one."])
    assert blocks[3][0] == "letter"
    assert blocks[4] == ("thought", ["Aah, a thought."])


def test_lines_are_cleaned_of_script_codes():
    assert sl.clean("#ff0000I acknowledge it.#ffffff") == "I acknowledge it."
    assert sl.clean("<ｃｕｔｅ> ......Battleeeeeeeeer") == "cute ...Battleeeer"
    assert sl.clean("`quoted'\\") == "'quoted'"


def test_broken_lines_are_joined_and_long_ones_split():
    assert sl.join_fragments(["...Hey,", "...have I...", "been able to?"]) == ["...Hey, ...have I... been able to?"]
    assert sl.join_fragments(["Done.", "Next."]) == ["Done.", "Next."]
    long = " ".join(["This is a sentence."] * 30)
    parts = sl.split_long([long])
    assert len(parts) > 1 and all(len(p) <= sl.MAX_LINE_CHARS for p in parts)


def test_only_lines_spoken_to_him_get_his_name_swapped(rules):
    addr = rules["addressee"]
    assert sl.spoken_to("Come, Battler.", addr)
    assert sl.spoken_to("Isn't that right, Ushiromiya Battleeer?!", addr)
    assert not sl.spoken_to("Battler isn't here at the moment.", addr)
    assert sl.address(["Come, Battler.", "Hey, Battleeeer!"], rules, "luna") == ["Come, luna.", "Hey, lunaaaa!"]
    assert sl.address(["Hey, Battleeeer!"], rules, "rex") == ["Hey, rex!"]


def test_dark_plot_and_other_speakers_are_filtered(rules):
    assert sl.judge_block("said", ["Hoh.", "Eat the entrails."], rules, False)[1].startswith("gore")
    assert sl.judge_block("said", ["Take off your clothes."], rules, False)[1].startswith("sexual")
    assert sl.judge_block("said", ["I'll kill the baby."], rules, False)[1] == "children and harm"
    kept, why = sl.judge_block("said", ["Hoh.", "Kinzo is old.", "How dull."], rules, False)
    assert kept == ["Hoh.", "How dull."] and not why
    assert sl.judge_block("said", ["Kinzo solved the epitaph."], rules, False)[0] is None
    assert sl.judge_block("said", ["Battler isn't here.", "Hoh."], rules, False)[0] is None
    assert sl.judge_block("said", ["Get away from me, Beatrice!"], rules, True)[1].startswith("someone else")
    assert sl.judge_block("said", ["Just a line."], rules, True)[1] == "doesn't clearly sound like her"
    assert sl.judge_block("said", ["I am the Golden Witch, Beatrice!"], rules, True)[0]
    assert sl.judge_block("letter", ["Dear all."], rules, False)[1] == "a letter, not chat"


def test_conversations_break_at_gaps_and_size():
    us = [{"source": "a", "block": b, "lines": ["x"]} for b in (1, 2, 3, 4, 5, 20, 21)]
    groups = sl.sessions_of(us)
    assert [len(g) for g in groups] == [4, 1, 2]


def test_records_look_like_scraped_messages_and_keep_the_other_side_as_context():
    sessions = [("nova", [["Hoh.", "How bold."], ["Indeed."]])]
    rows = sl.records(sessions, [["hi witch", "so?"]], __import__("random").Random(1))
    assert [r["content"] for r in rows] == ["Hoh.", "How bold.", "Indeed."]
    assert rows[0]["context"][-1] == {
        "speaker": "other",
        "content": "hi witch",
        "author_name": "nova",
        "author_name_synthetic": True,
    }
    assert rows[1]["context"][-1] == {"speaker": "target", "content": "Hoh."}
    assert rows[2]["context"][-1]["content"] == "so?"
    assert [int(r["id"]) for r in rows] == sorted(int(r["id"]) for r in rows)
    assert all(re.match(r"\d{4}-", r["timestamp"]) for r in rows)


def test_a_conversation_without_an_answer_is_left_out():
    sessions = [("nova", [["Hoh."]]), ("rex", [["How dull."]])]
    rows = sl.records(sessions, [None, ["meh"]], __import__("random").Random(1))
    assert [r["content"] for r in rows] == ["How dull."]


def test_the_other_side_is_checked_before_its_used(monkeypatch):
    answers = iter(
        [
            {"messages": ["are you a bot"]},
            {"messages": ["Hoh."]},
            {"messages": ["ok witch, impress me"]},
        ]
    )

    def fake_post(url, body, key):
        assert body["chat_template_kwargs"]["enable_thinking"] is False
        assert body["response_format"]["json_schema"]["schema"]["properties"]["messages"]["minItems"] == 1
        return {"choices": [{"message": {"content": json.dumps(next(answers))}}]}

    monkeypatch.setattr(sl, "post", fake_post)
    got = sl.ask("http://x", "", "", None, "Beatrice", "nova", [["Hoh."]])
    assert got == ["ok witch, impress me"]


def test_only_the_persona_and_style_note_are_kept_for_training(tmp_path, monkeypatch):
    src = tmp_path / "bea.yml"
    src.write_text('PERSONA: "a witch"\nSTYLE_NOTE: "short"\nIDENTITY_NOTE: "something else"\n', encoding="utf-8")
    out = tmp_path / "persona.source.yaml"
    monkeypatch.setattr(sl, "PERSONA_FILE", str(out))
    sl.save_persona(str(src))
    text = out.read_text(encoding="utf-8")
    assert "a witch" in text and "short" in text and "IDENTITY_NOTE" not in text


def test_a_letter_over_several_lines_is_one_letter_and_not_speech():
    text = '`Dear all.\nYou have little time.\nThere will be no ties.\'\n\n"Hoh."\n'
    blocks = sl.quoted_blocks(text)
    assert blocks == [("letter", ["Dear all.", "You have little time.", "There will be no ties."]), ("said", ["Hoh."])]
