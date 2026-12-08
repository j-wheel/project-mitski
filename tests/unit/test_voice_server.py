import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "tools"))

from voice_server import unloop


def test_whisper_loops_are_cut_to_three_and_real_repeats_stay():
    assert unloop("you you you you you you") == "you you you"
    assert unloop("Thank you. Thank you. Thank you. Thank you.") == "Thank you. Thank you. Thank you."
    assert unloop("no no no") == "no no no"
    assert unloop("i mean i mean i mean i mean it") == "i mean i mean i mean it"
    assert unloop("") == ""
