import asyncio
import random
from types import SimpleNamespace as NS

import pytest

from mitski.games import wordle_words as ww
from mitski.games.board import Board, BoardLost
from mitski.games.wordle import WordlePlayer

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


def tiles(word="", states=""):
    place = ("1st", "2nd", "3rd", "4th", "5th")
    said = {"g": "correct", "y": "present in another position", "-": "absent"}
    out = []
    for i in range(5):
        letter, state = word[i : i + 1], states[i : i + 1]
        label = f"{place[i]} letter, {letter.upper() or 'empty'}" + (f", {said[state]}" if state else "")
        out.append({"l": label, "c": "", "s": "", "t": letter})
    return out


def test_her_board_is_read_from_its_labels():
    rows = [tiles("crane", "g-y-g"), tiles("eerie", "yg--g"), tiles("so")] + [tiles()] * 3
    board = Board.of({"rows": rows, "others": 2, "keys": 26})
    assert board.history == [("crane", "g-y-g"), ("eerie", "yg--g")] and board.word(2) == "so"
    assert board.found and not board.over and ww.grid(board.history[:1]) == "🟩⬛🟨⬛🟩"


def test_a_row_still_flipping_isnt_a_guess_yet():
    board = Board.of({"rows": [tiles("crane", "g-y")] + [tiles()] * 5})
    assert board.history == [] and board.word(0) == "crane"


def test_a_board_is_over_when_solved_or_full():
    solved = Board.of({"rows": [tiles("crane", "ggggg")] + [tiles()] * 5})
    full = Board.of({"rows": [tiles("slate", "--g-g")] * 6})
    assert solved.won and solved.over and full.over and not full.won
    assert not Board.of({"rows": [tiles("crane", "ggggg")]}).found and not Board.of(None).over


class FakeGame:
    def __init__(self, answer, unknown=(), saved=()):
        self.answer, self.unknown, self.typed = answer, set(unknown), []
        self.rows = [(w, ww.feedback(w, answer)) for w in saved]
        self.browser, self.frame = NS(shot=self.nothing), None

    async def nothing(self, *args):
        return None

    clear = nothing

    async def read(self):
        rows = [tiles(w, p) for w, p in self.rows]
        return Board.of({"rows": rows + [tiles()] * (6 - len(rows)), "keys": 26})

    async def guess(self, word, turn):
        assert turn == len(self.rows)
        self.typed.append(word)
        if word in self.unknown:
            return "refused"
        self.rows.append((word, ww.feedback(word, self.answer)))
        return "played"


def solve(game, words=WORDS, known=None):
    player = WordlePlayer.__new__(WordlePlayer)
    player.weights = {}
    return asyncio.run(player._solve(game, words, known))


def test_she_plays_a_whole_game_and_skips_words_the_game_refuses():
    game = FakeGame("sound", unknown={"salet", "crane", "slate"})
    board = solve(game)
    assert board.won and board.history[-1][0] == "sound"
    assert len(game.typed) == len(set(game.typed))


def test_she_carries_on_from_a_board_thats_already_started():
    game = FakeGame("sound", saved=["crane", "slide"])
    board = solve(game)
    assert board.won and [w for w, _ in board.history[:2]] == ["crane", "slide"]
    assert not {"crane", "slide"} & set(game.typed)


def test_looking_it_up_gets_it_in_one_or_two():
    board = solve(FakeGame("geese"), known="geese")
    assert board.won and len(board.history) <= 2


def test_a_looked_up_answer_thats_wrong_is_dropped():
    board = solve(FakeGame("sound"), known="geese")
    assert board.won and board.history[-1][0] == "sound"


def test_an_answer_thats_on_no_list_is_spelled_out_from_the_colours():
    words = [w for w in WORDS if w != "zilch"]
    board = solve(FakeGame("zilch", saved=["zincs", "lynch"]), words)
    assert board.won and board.history[-1][0] == "zilch"


def test_a_game_that_refuses_everything_ends_instead_of_going_on_forever():
    class Stubborn(FakeGame):
        async def guess(self, word, turn):
            return "refused"

    with pytest.raises(BoardLost):
        solve(Stubborn("sound"))


def test_likely_answers_weigh_more_than_odd_words_and_plurals():
    weights = ww.weigh(["sound", "zilch", "vodun", "cakes"], ["sound"], ["cakes", "zilch"])
    assert weights["sound"] > weights["zilch"] > weights["cakes"] > weights["vodun"] > 0


def test_the_last_turn_is_always_a_word_that_can_be_the_answer():
    candidates = ["bound", "found", "hound", "mound", "pound", "round", "sound", "wound"]
    history = [("crane", "-----")] * 5
    assert ww.pick(candidates, WORDS, history, weights={"hound": 1.0}) == "hound"
    earlier = ww.pick(candidates, WORDS, history[:3], weights=ww.weigh(WORDS, WORDS))
    assert earlier in WORDS
