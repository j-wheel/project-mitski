import asyncio
from types import SimpleNamespace as N

import yaml

from mitski.core.identity import Identity
from mitski.memory.life import DEFAULT, Life, parse


def her():
    return Identity(N(HER_AGE=20, HER_GENDER="girl", HER_FROM="Portugal", HER_CITY="Lisbon"))


def test_she_never_says_another_age_gender_or_home():
    identity = her()
    for text in (
        "im 19 lol",
        "im a guy",
        "i'm not a girl",
        "my pronouns are he/him",
        "im twenty five",
        "im in my 30s",
        "i was born in 2001",
        "when i was 25 i went",
        "im a minor",
        "im just a teen",
        "im turning 25",
        "i live in porto",
        "im not portuguese",
        "im 25 years old",
    ):
        assert identity.wrong(text), text


def test_true_things_and_other_peoples_ages_are_fine():
    identity = her()
    for text in (
        "im 20",
        "im turning 21 in march",
        "when i was 13 we went to the algarve",
        "i was born in 2006" if 2006 in identity.birth_years() else "im 20",
        "im in my twenties",
        "i live in lisboa",
        "my brother is 16",
        "tiago is 16 years old",
        "im twenty minutes away",
        "im not a guy lol",
        "my pronouns are she/her",
    ):
        assert not identity.wrong(text), text


def life_with(entries_yaml=None):
    life = Life.__new__(Life)
    data = yaml.safe_load(entries_yaml) if entries_yaml else yaml.safe_load(DEFAULT.read_text(encoding="utf-8"))
    life.core, life.entries = parse(data)
    life.app = N(cfg=N(LIFE=True, LIFE_FACTS=4), memory=N(embed=N(active=False)))
    return life


def picked(life, text):
    return [e.about for e in asyncio.run(life.relevant(text))]


def test_the_default_life_story_is_rich_and_has_a_core():
    life = life_with()
    assert len(life.entries) >= 35 and "2006" in life.core and "Mochi" in life.core


def test_a_question_about_her_brings_up_just_what_fits():
    life = life_with()
    assert picked(life, "whats ur fav food") == ["food you love"]
    assert picked(life, "do u have any pets?") == ["cat Mochi"]
    assert "little brother Tiago" in picked(life, "whats ur brothers name")
    assert picked(life, "whats your happiest memory") == ["happiest memory"]


def test_small_talk_brings_up_nothing():
    life = life_with()
    for text in ("lol same", "gg that was a sick round", "my dog is so cute"):
        assert picked(life, text) == [], text


def test_entries_without_a_fact_are_skipped():
    life = life_with("core: hi\nentries:\n  - about: x\n    keys: [x]\n  - about: y\n    keys: [y]\n    fact: is y\n")
    assert [e.about for e in life.entries] == ["y"] and life.core == "hi"
