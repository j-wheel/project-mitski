from mitski.memory.machinery import Machinery

M = Machinery(lambda: ["mitski"])


def test_talk_about_her_being_an_ai_or_how_she_runs_is_found():
    for text in (
        "ur such a bot lol",
        "is mitski an ai?",
        "she runs on a 3090",
        "mitskis lora is trained on her real chats",
        "the qwen model is 27b",
        "we gave her a new system prompt",
        "who made mitski",
        "is she a real person",
        "your memory is wild",
        "mitski crashed again",
        "wheeler restarted you",
        "the bot is lagging",
        "her owner wheeler",
        "we should fine tune her",
        "talks about the llama-server",
        "chatgpt helped me with homework",
        "[image: a screenshot of a terminal showing log lines like 08:34:47 INFO vision image described]",
        "[image: a screenshot of a Python traceback with a KeyError]",
    ):
        assert M.found(text), text


def test_everyday_life_is_left_alone():
    for text in (
        "plays cs2 with bots every night",
        "got a new pc for christmas",
        "her sister has a 4090",
        "her PC cant handle vrchat and she plays with you",
        "is the owner of your Discord server, handles Dyno settings",
        "you told him your brain is fried",
        "a cousin named 22, The Creator",
        "her server is cool",
        "Llama is a 13-year-old in your server",
        "is a gemini",
        "lifts weights at the gym",
        "ai que fofo",
    ):
        assert not M.found(text), text


def test_what_the_notes_model_wrote_is_scrubbed():
    data = {
        "new_facts": [
            {"fact": "plays valorant", "evidence": "i play valorant"},
            {"fact": "thinks you're a bot", "evidence": "ur a bot"},
        ],
        "profile": {"age": {"value": "19", "evidence": "im 19"}, "job": {"value": "ai engineer", "evidence": "x"}},
        "conversation": {"summary": "you talked about valorant. he asked if you were an ai.", "mood": "fun"},
        "about_her": ["runs on a 3090", "loves cats"],
        "look_up": ["deepseek (ai model)", "laufey (singer)"],
        "bond": "you roast each other about being a bot",
    }
    out = M.scrub(data)
    assert [f["fact"] for f in out["new_facts"]] == ["plays valorant"]
    assert list(out["profile"]) == ["age"]
    assert out["conversation"]["summary"] == "you talked about valorant."
    assert out["about_her"] == ["loves cats"] and out["look_up"] == ["laufey (singer)"]
    assert out["bond"] == ""
