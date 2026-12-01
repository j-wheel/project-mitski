import yaml

CONFIG = """TYPO_CHANCE: 0.03 # chance a message gets one small typo,
             # a bit more in long messages
PERSONA: "a # in quotes stays" # who she is
ROUTINE_GAMES: ["Roblox",
                "Minecraft"] # the games she plays
               # written the way discord shows them
STALE_SEC: 240
"""


def test_saving_keeps_each_options_own_comment_and_lists_over_lines(make_cfg, paths):
    paths.config_dir.mkdir(parents=True, exist_ok=True)
    paths.config.write_text(CONFIG, encoding="utf-8")
    cfg = make_cfg()
    cfg.save_value("TYPO_CHANCE", 0.05)
    cfg.save_value("PERSONA", "you are # her")
    cfg.save_value("ROUTINE_GAMES", ["VALORANT"])
    cfg.save_value("STALE_SEC", 300)
    text = paths.config.read_text(encoding="utf-8")
    assert text.count("a bit more in long messages") == 1 and text.count("chance a message gets one small typo") == 1
    assert "TYPO_CHANCE: 0.05 # chance a message gets one small typo," in text
    assert 'PERSONA: "you are # her" # who she is' in text
    assert 'ROUTINE_GAMES: ["VALORANT"] # the games she plays' in text and "Minecraft" not in text
    assert "STALE_SEC: 300\n" in text
    saved = yaml.safe_load(text)
    assert saved["ROUTINE_GAMES"] == ["VALORANT"] and saved["PERSONA"] == "you are # her"
