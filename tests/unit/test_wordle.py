import asyncio
import random
from types import SimpleNamespace as NS

import pytest

from mitski.games import wordle_words as ww
from mitski.games.wordle import WordlePlayer, row_pattern, rows_from_tiles

WORDS = ww.clean_words(
    """crane slate trace crate stare raise arise salet least roate apple angle ample maple eagle
    lemon melon solar polar sonar tonal total vocal focal local loyal royal rival viral vital
    pound mound round sound wound bound found hound fount mount count court could would mould
    shine shire spine spire swine snide slide glide guide pride bride bribe tribe trice price
    sassy gassy massy brass glass class grass crass blast boast coast roast toast feast beast
    abbey kayak llama level civic radar rotor tenet sense geese eerie"""
)


@pytest.mark.parametrize(
    ("guess", "answer", "pattern"),
    [
        ("crane", "crane", "ggggg"),
        ("slate", "crane", "--g-g"),
        ("eerie", "geese", "yg--g"),
        ("sassy", "brass", "yy-g-"),
        ("llama", "level", "gy---"),
        ("abbey", "kayak", "y---y"),
    ],
)
def test_feedback_matches_how_wordle_colours_repeats(guess, answer, pattern):
    assert ww.feedback(guess, answer) == pattern


@pytest.mark.parametrize("answer", ["sound", "geese", "brass", "rotor", "shire", "kayak", "eerie", "tribe"])
def test_playing_honestly_solves_it_within_six_from_the_colours_alone(answer):
    rng, history, candidates = random.Random(1), [], list(WORDS)
    while len(history) < 6:
        guess = ww.pick(candidates, WORDS, history, rng)
        history.append((guess, ww.feedback(guess, answer)))
        if guess == answer:
            break
        candidates = ww.narrow(candidates, history)
        assert answer in candidates
    assert history[-1] == (answer, "ggggg")


def test_the_answer_is_found_in_what_a_search_says():
    assert ww.answer_from("Today's Wordle answer is CRANE, here's a hint", WORDS) == "crane"
    assert ww.answer_from('the solution for today: "slate"', WORDS) == "slate"
    assert ww.answer_from("no spoilers here, play first", WORDS) is None


def test_tiles_read_from_the_page():
    tiles = [
        {"s": s, "t": c, "k": "", "l": ""}
        for s, c in zip(["absent", "correct", "present", "absent", "correct"], "slate", strict=True)
    ]
    tiles += [{"s": "empty", "t": "", "k": "", "l": ""}] * 25
    tiles += [{"s": "correct", "t": "a", "k": "a", "l": ""}]
    rows = rows_from_tiles(tiles)
    assert row_pattern(rows[0]) == "-gy-g" and row_pattern(rows[1]) is None
    labelled = [
        {"s": "", "t": "", "k": "", "l": f"{n} letter, {c}, {s}"}
        for n, c, s in [
            ("1st", "C", "correct"),
            ("2nd", "R", "absent"),
            ("3rd", "A", "present in another position"),
            ("4th", "N", "absent"),
            ("5th", "E", "correct"),
        ]
    ]
    assert row_pattern(rows_from_tiles(labelled)[0]) == "g-y-g"
    assert ww.grid([("crane", "g-y-g")]) == "🟩⬛🟨⬛🟩"


class FakeGame:
    def __init__(self, answer, unknown=()):
        self.answer, self.unknown, self.rows, self.typed = answer, set(unknown), [], []


def player_against(game, monkeypatch, cheat=None):
    player = WordlePlayer.__new__(WordlePlayer)

    async def typed(browser, frame, word):
        game.typed.append(word)
        if word not in game.unknown:
            game.rows.append(ww.feedback(word, game.answer))

    async def row(browser, frame, turn):
        return game.rows[turn] if turn < len(game.rows) else None

    async def nothing(*args):
        return None

    monkeypatch.setattr(player, "_type", typed)
    monkeypatch.setattr(player, "_row", row)
    monkeypatch.setattr(player, "_erase", nothing)
    monkeypatch.setattr("mitski.games.wordle.FLIP_WAIT", 0)
    return player, NS(shot=nothing)


def test_she_plays_a_whole_game_and_skips_words_the_game_refuses(monkeypatch):
    game = FakeGame("sound", unknown={"crane", "slate"})
    player, browser = player_against(game, monkeypatch)
    history = asyncio.run(player._solve(browser, None, WORDS, None))
    assert history[-1] == ("sound", "ggggg") and len(history) <= 6
    assert all(g not in game.unknown for g, _ in history)


def test_cheating_gets_it_in_one_or_two(monkeypatch):
    game = FakeGame("geese")
    player, browser = player_against(game, monkeypatch)
    history = asyncio.run(player._solve(browser, None, WORDS, "geese"))
    assert history[-1] == ("geese", "ggggg") and len(history) <= 2
