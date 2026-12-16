import pytest

from mitski.social.ages import read_adult, read_signal


@pytest.mark.parametrize(
    "role",
    [
        "Brew Sage - Level 80+",
        "Level 15+",
        "Lvl 16",
        "Dazed lvl 10+",
        "Rank 17",
        "100+ messages",
        "Top 20",
        "#14",
        "17th place",
        "Season 18",
        "1k+ messages",
        "40+",
    ],
)
def test_levels_ranks_and_counts_are_not_ages(role):
    assert read_signal(role, "r") is None and read_adult(role, "r") is None


@pytest.mark.parametrize(
    ("role", "age"), [("18+", 18), ("21+", 21), ("Age: 19", 19), ("she/her | 22", 22), ("age 40+", 40)]
)
def test_real_age_roles_still_count(role, age):
    assert read_adult(role, "r").age == age


@pytest.mark.parametrize(("role", "age"), [("16", 16), ("13-15", 13), ("15 y/o", 15), ("15+", 15)])
def test_minor_roles_still_count(role, age):
    assert read_signal(role, "r").age == age


async def test_wrong_role_ages_already_saved_are_dropped_with_the_age_in_her_memory(world):
    ages, memory, anna = world.app.ages, world.app.memory, world.people["anna"]
    why = "their role 'Brew Sage - Level 80+' says \"80+\""
    ages.adults[str(anna.id)] = {"roles": {"age": 80, "why": why, "t": 1}}
    ages.flags["7"] = {"roles": {"age": 10, "why": "their role 'Level 10+' says \"10+\"", "t": 1}}
    ages.adults["8"] = {"roles": {"age": 21, "why": "their role '21+' says \"21+\"", "t": 1}}
    d = memory._migrate({"name": "anna", "first_seen": 0, "last_seen": 0})
    d["slots"]["age"] = {"v": 80, "src": "said", "q": why, "t": 1}
    memory.people[str(anna.id)] = d
    wrong = ages.recheck()
    assert len(wrong) == 2 and str(anna.id) not in ages.adults and "7" not in ages.flags and "8" in ages.adults
    assert "age" not in d["slots"]
