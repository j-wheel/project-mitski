import json

import pytest

from mitski.core.text import chunks, cut, words_only
from mitski.llm.client import drop_unfinished, fitted, fitted_json, loosened, trim_words


@pytest.mark.parametrize(
    ("text", "limit", "out"),
    [
        ("hello", 10, "hello"),
        ("hello world", 6, "hello…"),
        (None, 3, ""),
        ("do u remember the ibuypower katowice sticker", 30, "do u remember the ibuypower…"),
        ("abcdefghijklmnopqrstuvwxyz", 10, "abcdefghi…"),
        ("one two, three four", 10, "one two…"),
    ],
)
def test_cut_ends_on_a_whole_word(text, limit, out):
    assert cut(text, limit) == out


def test_long_lines_become_several_messages_at_a_sentence_or_word():
    text = ("This is a sentence. " * 150).strip()
    parts = chunks(text, 1900)
    assert len(parts) > 1 and all(len(p) <= 1900 for p in parts)
    assert all(p.endswith(".") for p in parts)
    assert " ".join(parts) == text
    assert chunks("short", 1900) == ["short"]


def test_file_names_and_queries_keep_whole_words():
    assert words_only("a-screenshot-of-a-young-person-with-a-surprised-face", 40, "-") == (
        "a-screenshot-of-a-young-person-with-a"
    )
    assert words_only("ibuypower katowice 2014 sticker red one", 30) == "ibuypower katowice 2014"
    assert words_only("", 10) == ""


def test_text_fields_get_room_to_finish_but_format_fields_dont():
    schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "maxLength": 100},
            "at_time": {"type": "string", "maxLength": 5},
            "facts": {"type": "array", "items": {"type": "string", "maxLength": 40}},
        },
    }
    loose = loosened(schema)
    assert loose["properties"]["status"]["maxLength"] > 100
    assert loose["properties"]["at_time"]["maxLength"] == 5
    assert loose["properties"]["facts"]["items"]["maxLength"] > 40
    assert schema["properties"]["status"]["maxLength"] == 100


def test_an_answer_that_ran_long_is_trimmed_back_at_a_word_or_sentence():
    assert trim_words("playing valorant with my friends tonight", 30) == "playing valorant with my"
    assert trim_words("Found it. It shows a red sticker with a lion on it", 30) == "Found it. It shows a red"
    assert trim_words("It shows a red sticker. It has a lion on it", 30) == "It shows a red sticker."
    assert trim_words("short", 30) == "short"
    schema = {"type": "object", "properties": {"top": {"type": "string", "maxLength": 20}}}
    assert fitted({"top": "when the lora finally trains overnight"}, schema) == {"top": "when the lora"}
    raw = json.dumps({"top": "when the lora finally trains overnight", "n": 3})
    assert json.loads(fitted_json(raw, schema)) == {"top": "when the lora", "n": 3}
    assert fitted_json("not json", schema) == "not json"


def test_a_cut_off_line_without_punctuation_loses_its_half_word():
    assert drop_unfinished("lol thats so crazy i didnt kn") == "lol thats so crazy i didnt"
    assert drop_unfinished("one line\nanother one\nand this got cu") == "one line\nanother one"
    assert drop_unfinished("It shows a cat. It is sitting on a ch") == "It shows a cat."
    assert drop_unfinished("ok sure") == "ok sure"
