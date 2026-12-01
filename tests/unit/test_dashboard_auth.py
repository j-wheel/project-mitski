import json
import time

from mitski.dashboard.auth import TRIES, TRIES_WINDOW_SEC, Auth, pin_problem


def made(tmp_path, data=None):
    path = tmp_path / "dashboard.json"
    if data is not None:
        path.write_text(json.dumps(data), encoding="utf-8")
    return Auth(path, iterations=1000), path


def test_the_pin_is_kept_only_as_a_salted_hash(tmp_path):
    a, path = made(tmp_path)
    assert not a.pin_set and not a.check_pin("123456")
    a.set_pin("open-sesame")
    text = path.read_text(encoding="utf-8")
    stored = json.loads(text)["pin"]
    assert "open-sesame" not in text and len(bytes.fromhex(stored["salt"])) == 16
    assert stored["algo"] == "pbkdf2_sha256" and stored["iterations"] == 1000
    assert a.check_pin("open-sesame") and not a.check_pin("open-sesame ") and not a.check_pin("")
    b, _ = made(tmp_path)
    assert b.check_pin("open-sesame")
    c, _ = made(tmp_path / "other")
    c.set_pin("open-sesame")
    assert c.data["pin"]["hash"] != a.data["pin"]["hash"]


def test_pins_need_six_characters(tmp_path):
    assert pin_problem("12345") and pin_problem(" 123456") and pin_problem("x" * 200)
    assert pin_problem("123456") is None and pin_problem("hunter two") is None


def test_sessions_are_kept_as_hashes_and_a_new_pin_ends_them(tmp_path):
    a, path = made(tmp_path)
    a.set_pin("123456")
    sid = a.new_session()
    assert a.valid(sid) and not a.valid("made-up") and not a.valid(None)
    assert sid not in path.read_text(encoding="utf-8")
    assert made(tmp_path)[0].valid(sid)
    a.set_pin("654321")
    assert not a.valid(sid)
    sid = a.new_session()
    a.end(sid)
    assert not a.valid(sid)


def test_old_sessions_run_out(tmp_path):
    a, _ = made(tmp_path)
    a.set_pin("123456")
    sid = a.new_session()
    for key in a.data["sessions"]:
        a.data["sessions"][key] = time.time() - 1
    assert not a.valid(sid)


def test_wrong_guesses_wait_and_the_old_plain_token_is_dropped(tmp_path):
    a, path = made(tmp_path, {"token": "plain-old-token"})
    assert "plain-old-token" not in path.read_text(encoding="utf-8")
    now = 1000.0
    for _ in range(TRIES):
        assert a.wait_for("1.2.3.4", now) == 0
        a.missed("1.2.3.4", now)
    assert a.wait_for("1.2.3.4", now) > 0 and a.wait_for("5.6.7.8", now) == 0
    assert a.wait_for("1.2.3.4", now + TRIES_WINDOW_SEC + 1) == 0
    a.missed("9.9.9.9", now)
    a.got_in("9.9.9.9")
    assert a.wait_for("9.9.9.9", now) == 0
