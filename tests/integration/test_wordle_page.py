import json
from urllib.parse import parse_qs, urlsplit

import pytest

from mitski.games import wordle, wordle_words
from mitski.games.browser import DiscordBrowser
from mitski.testing.world import build_world

WORDS = wordle_words.clean_words(
    """crane slate trace crate stare raise arise salet least roate apple angle ample maple eagle
    lemon melon solar polar sonar tonal total vocal focal local loyal royal rival viral vital
    pound mound round sound wound bound found hound fount mount count court could would mould
    shine shire spine spire swine snide slide glide guide pride bride bribe tribe trice price
    sassy gassy massy brass glass class grass crass blast boast coast roast toast feast beast"""
)

DISCORD = """<!doctype html><body>
<nav aria-label="Servers"><div data-list-id="guildsnav">servers</div></nav>
<ol data-list-id="chat-messages">
  <li id="chat-messages-1-1"><span>Wordle</span> anna is playing</li>
  <li id="chat-messages-1-2"><button aria-label="Play" onclick="hit('chat')" style="width:40px;height:40px"></button></li>
  <li id="chat-messages-1-3">join my server <button onclick="hit('chat')">Join</button></li>
</ol>
<div role="textbox" data-slate-editor="true" contenteditable="true">chat</div>
<button aria-label="Apps" onclick="openApps()">apps</button>
<div id="layer"></div>
<script>
const opts = OPTS; window.hits = []; let plays = 0;
function hit(what) { window.hits.push(what); }
function openApps() {
  layer.innerHTML = `<div><input placeholder="Search apps"><div><div><span onclick="page()">Wordle</span></div></div></div>`;
}
function page() { layer.innerHTML = `<div><h2>Wordle</h2><button onclick="play()">Play</button><button>Launch in DM</button></div>`; }
function play() {
  plays++;
  if (plays <= (opts.lostPlays || 0)) return;
  if (opts.refused) {
    layer.innerHTML = `<div role="dialog"><h1>Failed to Launch Activity</h1><p>You do not have permissions to use Activities in this channel.</p><button>Okay</button></div>`;
    return;
  }
  layer.innerHTML = `<iframe style="width:900px;height:560px" src="https://1.discordsays.com/?o=${encodeURIComponent(JSON.stringify(opts))}"></iframe>`;
}
</script></body>"""

GAME = """<!doctype html><body><div id="root"></div><div id="toast"></div><div id="over"></div>
<script>
const o = OPTS, saved = JSON.parse(SAVED), answer = o.answer, rows = [];
let typed = '', busy = false, ready = false, enters = 0;
const ORD = ['1st', '2nd', '3rd', '4th', '5th'];
const SAY = {g: 'correct', y: 'present in another position', '-': 'absent'}, CLS = {g: 'Correct', y: 'Present', '-': 'Absent'};
function score(w, a) {
  const out = ['-', '-', '-', '-', '-'], left = {};
  for (let i = 0; i < 5; i++) if (w[i] === a[i]) out[i] = 'g'; else left[a[i]] = (left[a[i]] || 0) + 1;
  for (let i = 0; i < 5; i++) if (out[i] !== 'g' && left[w[i]]) { out[i] = 'y'; left[w[i]]--; }
  return out.join('');
}
function key(k) {
  let best = '';
  for (const [w, p] of rows) for (let i = 0; i < p.length; i++) if (w[i] === k) best = best === 'g' || p[i] === 'g' ? 'g' : best === 'y' || p[i] === 'y' ? 'y' : '-';
  return best ? `${k} ${CLS[best].toLowerCase()}` : `add ${k}`;
}
function tile(i, c, s) {
  if (o.hideTyped && c && !s) c = '';
  const label = c ? `${ORD[i]} letter, ${c.toUpperCase()}${s ? ', ' + SAY[s] : ''}` : `${ORD[i]} letter, empty`;
  return `<div class="TileContainer TileState${s ? CLS[s] : 'Default'}" role="img" aria-roledescription="tile" aria-label="${label}" style="width:30px;height:30px;display:inline-block">${c || ''}</div>`;
}
function grid(list, mine) {
  let out = '';
  for (let r = 0; r < 6; r++) {
    const [w, p] = list[r] || ['', ''];
    const tiles = [0, 1, 2, 3, 4].map(i => tile(i, w[i], p && p[i])).join('');
    out += mine ? `<div class="BoardGridColumn" role="group" aria-label="Row ${r + 1}">${tiles}</div>` : tiles;
  }
  return out;
}
function draw() {
  const others = (o.others || []).map(ws => `<div class="BoardContainer"><div class="BoardGridWrapped" style="width:60px">${grid(ws.map(w => [w, score(w, answer)]), false)}</div></div>`).join('');
  const mine = [...rows]; if (typed) mine.push([typed, '']);
  root.innerHTML = `<div>${others}</div><div role="main"><div class="BoardContainer"><div class="BoardGridRow" style="width:300px">${grid(mine, true)}</div></div>
    <div role="group" aria-label="Keyboard">${[...'qwertyuiopasdfghjklzxcvbnm'].map(k => `<button type="button" aria-label="${key(k)}" onclick="add('${k}')">${k}</button>`).join('')}
    <button type="button" onclick="enter()"><div>enter</div></button><button type="button" aria-label="backspace" onclick="back()"></button></div></div>`;
}
function toastIt(t) { toast.textContent = t; setTimeout(() => { toast.textContent = ''; }, 1500); }
function add(k) { if (!busy && typed.length < 5) { typed += k; draw(); } }
function back() { if (!busy) { typed = typed.slice(0, -1); draw(); } }
function enter() {
  if (busy || typed.length < 5) return;
  if (++enters <= (o.lostEnters || 0)) return;
  if ((o.unknown || []).includes(typed)) return toastIt('Not in word list');
  if (o.hard) for (const [w, p] of rows) for (let i = 0; i < 5; i++)
    if (p[i] === 'g' && typed[i] !== w[i]) return toastIt(`${ORD[i]} letter must be ${w[i].toUpperCase()}`);
  busy = true; const word = typed, full = score(word, answer); let shown = 0; typed = '';
  rows.push([word, '']); draw();
  const step = setInterval(() => {
    shown++; rows[rows.length - 1] = [word, full.slice(0, shown)]; draw();
    if (shown === 5) { clearInterval(step); busy = false; fetch('https://1.discordsays.com/save?rows=' + encodeURIComponent(JSON.stringify(rows))); }
  }, o.flip || 60);
}
if (o.popup) over.innerHTML = `<div role="dialog" style="position:fixed;inset:0;background:#0008"><button onclick="over.innerHTML=''">Close</button></div>`;
draw();
setTimeout(() => { rows.push(...saved); draw(); }, o.late || 0);
if (o.live) setInterval(() => { o.others[0].push(o.live.shift() || 'slate'); o.others[0] = o.others[0].slice(0, 6); draw(); }, 400);
</script></body>"""


class Stage:
    def __init__(self, opts, saved=()):
        self.opts, self.saved, self.page, self.sessions, self.crash_after = opts, list(saved), None, 0, None

    async def route(self, route):
        url = urlsplit(route.request.url)
        if url.path == "/save":
            self.saved = json.loads(parse_qs(url.query)["rows"][0])
            await route.fulfill(status=204)
            if self.crash_after and len(self.saved) >= self.crash_after:
                self.crash_after = None
                await self.page.close()
            return
        if (url.hostname or "").endswith("discordsays.com"):
            html = GAME.replace("OPTS", json.dumps(self.opts)).replace("SAVED", json.dumps(json.dumps(self.saved)))
            return await route.fulfill(content_type="text/html", body=html)
        if url.hostname == "discord.com":
            return await route.fulfill(content_type="text/html", body=DISCORD.replace("OPTS", json.dumps(self.opts)))
        await route.abort()


@pytest.fixture
async def playing(paths, monkeypatch):
    world = build_world(paths, {"WORDLE": True, "WORDLE_COMMENT": False, "WORDLE_HEADLESS": True}).script()
    player = world.app.wordle
    player.words = list(WORDS)
    player.weights = wordle_words.weigh(WORDS, WORDS)

    async def play(opts, saved=(), crash_after=None, again=False):
        stage = Stage(opts, saved)
        stage.crash_after = crash_after

        class Browser(DiscordBrowser):
            async def __aenter__(self):
                await super().__aenter__()
                stage.sessions += 1
                stage.page = self.page
                await self.ctx.route("**/*", stage.route)
                return self

            async def __aexit__(self, *exc):
                try:
                    stage.hits = await self.page.evaluate("window.hits")
                except Exception:
                    stage.hits = []
                await super().__aexit__(*exc)

        monkeypatch.setattr(wordle, "DiscordBrowser", Browser)
        out = await player.play(world.channel, again=again)
        if player.missing:
            pytest.skip(f"no browser here: {player.missing}")
        return out, stage, player.data

    try:
        yield play
    finally:
        await world.app.tasks.cancel_all()


def check_solved(out, data, answer):
    last = data["results"][-1]
    assert last["won"] and last["guesses"][-1] == answer and not last["already"], (out, data)
    assert data["last"] == last["day"] and out == f"{len(last['guesses'])}/6"
    return last


async def test_others_who_already_played_are_never_mistaken_for_her_board(playing):
    others = [["sassy", "gassy", "massy", "brass", "glass", "class"], ["crane", "mound"]]
    out, stage, data = await playing({"answer": "mound", "others": others})
    check_solved(out, data, "mound")
    assert stage.hits == [] and stage.sessions == 1


async def test_someone_playing_at_the_same_time_doesnt_mix_into_her_guesses(playing):
    opts = {"answer": "royal", "others": [["crane"]], "live": ["loyal", "local", "vocal", "royal"]}
    out, stage, data = await playing(opts)
    check_solved(out, data, "royal")
    assert [g for g, _ in stage.saved] == data["results"][-1]["guesses"]


async def test_play_is_pressed_again_when_the_first_click_gets_lost(playing, monkeypatch):
    monkeypatch.setattr(DiscordBrowser._opening, "__defaults__", (1.5,))
    out, stage, data = await playing({"answer": "tribe", "lostPlays": 2})
    check_solved(out, data, "tribe")
    assert stage.hits == [] and stage.sessions == 1


async def test_no_permission_is_said_right_away_and_that_channel_is_left_alone(playing):
    out, stage, data = await playing({"answer": "tribe", "refused": True})
    assert "You do not have permissions to use Activities" in out and stage.sessions == 1
    assert len(data["refused"]) == 1 and "last" not in data


async def test_her_saved_progress_loading_late_is_picked_up(playing):
    saved = [[g, wordle_words.feedback(g, "shire")] for g in ("crane", "slide")]
    out, _, data = await playing({"answer": "shire", "late": 900, "others": [["shire"]]}, saved)
    last = check_solved(out, data, "shire")
    assert last["guesses"][:2] == ["crane", "slide"]


async def test_a_crash_mid_game_carries_on_from_the_same_board(playing):
    out, stage, data = await playing({"answer": "wound"}, crash_after=1)
    check_solved(out, data, "wound")
    assert stage.sessions == 2


async def test_refused_words_lost_enters_and_popups_cost_her_nothing(playing):
    opts = {"answer": "boast", "unknown": ["salet", "crate", "trace"], "lostEnters": 1, "popup": True, "flip": 250}
    out, _, data = await playing(opts)
    last = check_solved(out, data, "boast")
    assert not set(last["guesses"]) & set(opts["unknown"])


async def test_hard_mode_is_noticed_and_played_by_its_rules(playing):
    out, _, data = await playing({"answer": "hound", "hard": True})
    check_solved(out, data, "hound")


async def test_her_own_finished_board_isnt_played_again(playing):
    saved = [[g, wordle_words.feedback(g, "price")] for g in ("crane", "price")]
    out, _, data = await playing({"answer": "price"}, saved)
    last = data["results"][-1]
    assert last["already"] and last["won"] and last["score"] == 2 and "already solved" in out


async def test_typed_letters_that_cant_be_read_back_dont_stop_her(playing):
    out, _, data = await playing({"answer": "royal", "hideTyped": True})
    check_solved(out, data, "royal")
