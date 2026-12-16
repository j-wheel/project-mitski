import asyncio
import random
import re
import time
from dataclasses import dataclass, field

from mitski.core import logs
from mitski.games import wordle_words as ww

log = logs.get("wordle")

TURNS = 6
LETTERS = 5
READY_WAIT = 75
STABLE_WAIT = 1.6
FLIP_WAIT = 10.0
POLL = 0.3
CLICK_MS = 3000
REFUSED_AFTER = 4.0
TYPE_TRIES = 4
BOARD_JS = """() => {
  const TILE = '[aria-roledescription="tile"], [data-testid="tile"], [data-state]:not(button)';
  const KEY = /^\\s*(?:add\\s+[a-z]|[a-z]\\s+(?:absent|present|correct))\\s*$/i;
  const size = e => { const r = e.getBoundingClientRect(); return r.width * r.height; };
  const read = e => ({
    l: e.getAttribute('aria-label') || '',
    c: typeof e.className === 'string' ? e.className : '',
    s: e.getAttribute('data-state') || '',
    t: (e.textContent || '').trim().slice(0, 3),
  });
  const small = e => !!e.closest('.BoardGridWrapped');
  const boards = new Map();
  for (const g of document.querySelectorAll('[role="group"][aria-label]')) {
    const m = /^\\s*row\\s*(\\d)/i.exec(g.getAttribute('aria-label') || '');
    const tiles = m && !small(g) ? [...g.querySelectorAll(TILE)] : [];
    if (tiles.length !== 5) continue;
    const key = g.parentElement;
    if (!boards.has(key)) boards.set(key, []);
    boards.get(key).push([Number(m[1]), tiles.map(read)]);
  }
  const whole = [...boards.entries()].filter(([, rows]) => rows.length === 6);
  whole.sort(([a], [b]) => (!!b.closest('[role="main"], main') - !!a.closest('[role="main"], main')) || size(b) - size(a));
  let rows = whole.length ? whole[0][1].sort((a, b) => a[0] - b[0]).map(r => r[1]) : [];
  if (!rows.length) {
    const grids = new Set();
    for (const t of document.querySelectorAll(TILE)) {
      let p = t.parentElement;
      while (p && p.querySelectorAll(TILE).length < 30) p = p.parentElement;
      if (p && !small(t) && p.querySelectorAll(TILE).length === 30 && p.getBoundingClientRect().width >= 150) grids.add(p);
    }
    const big = [...grids].sort((a, b) => size(b) - size(a))[0];
    if (big) {
      const tiles = [...big.querySelectorAll(TILE)].map(read);
      rows = [0, 1, 2, 3, 4, 5].map(i => tiles.slice(i * 5, i * 5 + 5));
    }
  }
  const body = document.body ? document.body.innerText : '';
  return {
    rows,
    others: document.querySelectorAll('.BoardGridWrapped').length,
    keys: [...document.querySelectorAll('button')].filter(e => KEY.test(e.getAttribute('aria-label') || '') || /^[a-z]$/i.test(e.getAttribute('data-key') || '')).length,
    text: body.slice(0, 4000),
  };
}"""
LABEL_LETTER = re.compile(r"letter,\s*([a-z])\b", re.I)
CLASS_STATE = re.compile(r"TileState(Absent|Present|Correct)\b", re.I)
NOT_A_WORD = re.compile(r"not in (?:the )?word ?list|not a (?:valid )?word|invalid word", re.I)
HARD_MODE = re.compile(r"\bmust (?:be|contain)\b", re.I)
OPEN_BUTTONS = re.compile(
    r"^\s*(?:play|start|continue|got it|let'?s go|play as guest|continue as guest|play wordle|play now|close|×)\s*$",
    re.I,
)
STATE_OF = {"absent": ww.GREY, "present": ww.YELLOW, "correct": ww.GREEN}


class BoardLost(RuntimeError):
    pass


def read_tile(tile):
    label = str(tile.get("l") or "")
    letter, state = ww.read_label(label)
    if state is None:
        m = CLASS_STATE.search(str(tile.get("c") or ""))
        state = STATE_OF.get(m.group(1).lower() if m else str(tile.get("s") or "").lower())
    if letter is None:
        m = LABEL_LETTER.search(label)
        text = str(tile.get("t") or "").strip().lower()
        letter = m.group(1).lower() if m else text if re.fullmatch(r"[a-z]", text) else ""
    return letter, state if letter else None


@dataclass
class Board:
    rows: list = field(default_factory=list)
    others: int = 0
    keys: int = 0
    text: str = ""

    @classmethod
    def of(cls, raw):
        raw = raw or {}
        rows = [[read_tile(t) for t in row] for row in raw.get("rows") or []]
        if len(rows) != TURNS or any(len(r) != LETTERS for r in rows):
            rows = []
        return cls(rows, int(raw.get("others") or 0), int(raw.get("keys") or 0), str(raw.get("text") or ""))

    @property
    def found(self):
        return bool(self.rows)

    def word(self, i):
        return "".join(letter for letter, _ in self.rows[i]) if i < len(self.rows) else ""

    def pattern(self, i):
        states = [s for _, s in self.rows[i]] if i < len(self.rows) else []
        return "".join(states) if len(states) == LETTERS and all(states) else None

    @property
    def history(self):
        out = []
        for i in range(len(self.rows)):
            pattern = self.pattern(i)
            if pattern is None:
                break
            out.append((self.word(i), pattern))
        return out

    @property
    def won(self):
        history = self.history
        return bool(history) and history[-1][1] == ww.GREEN * LETTERS

    @property
    def over(self):
        return self.found and (self.won or len(self.history) >= TURNS)


class WordleGame:
    def __init__(self, browser):
        self.browser = browser
        self.frame = None

    async def _look(self, frame):
        try:
            return Board.of(await frame.evaluate(BOARD_JS))
        except Exception as e:
            log.debug("couldn't look at the game: %r", e)
            return Board()

    async def look(self):
        if self.frame is not None and not self.frame.is_detached():
            board = await self._look(self.frame)
            if board.found:
                return board
        for frame in self.browser.game_frames():
            board = await self._look(frame)
            if board.found:
                self.frame = frame
                return board
        return Board()

    async def read(self, timeout=20):
        until = time.monotonic() + timeout
        while True:
            board = await self.look()
            if board.found:
                return board
            if time.monotonic() >= until:
                raise BoardLost("couldn't find her own board in the game")
            await self.open_up()
            await asyncio.sleep(POLL)

    async def ready(self, timeout=READY_WAIT):
        until, last, since = time.monotonic() + timeout, None, 0.0
        while time.monotonic() < until:
            await self.browser.check_launch()
            board = await self.look()
            if board.found and (board.keys >= 26 or board.over):
                if last is not None and board.rows == last.rows:
                    if time.monotonic() - since >= STABLE_WAIT:
                        return board
                else:
                    last, since = board, time.monotonic()
            else:
                last = None
                await self.open_up()
            await asyncio.sleep(POLL)
        raise BoardLost("the game opened but her board never showed up")

    async def open_up(self):
        for frame in self.browser.game_frames():
            try:
                buttons = frame.get_by_role("button", name=OPEN_BUTTONS)
                for i in range(await buttons.count()):
                    if await buttons.nth(i).is_visible():
                        await buttons.nth(i).click(timeout=CLICK_MS)
                        await asyncio.sleep(0.6)
                        return True
            except Exception:
                continue
        return False

    async def _press(self, locator):
        target = locator.first
        try:
            await target.click(timeout=CLICK_MS)
        except Exception:
            await self.open_up()
            await target.dispatch_event("click", timeout=CLICK_MS)

    async def press(self, key):
        frame = self.frame
        names = {
            "enter": 'button[aria-label="enter" i], button[data-key="↵"], button[data-key="enter" i]',
            "backspace": 'button[aria-label="backspace" i], button[data-key="←"], button[data-key="backspace" i]',
        }
        labels = [f"add {key}", *(f"{key} {state}" for state in STATE_OF)]
        letter = ", ".join([*(f'button[aria-label="{label}" i]' for label in labels), f'button[data-key="{key}"]'])
        selector = names.get(key, letter)
        button = frame.locator(selector)
        if not await button.count() and key == "enter":
            button = frame.get_by_role("button", name=re.compile(r"^\s*enter\s*$", re.I))
        if not await button.count():
            raise BoardLost(f"the game's keyboard has no {key} key")
        await self._press(button)

    async def clear(self, turn):
        for _ in range(3):
            left = len((await self.read()).word(turn))
            if not left:
                return
            for _ in range(left):
                await self.press("backspace")
                await asyncio.sleep(0.06)
            await asyncio.sleep(0.25)

    async def type(self, word, turn):
        for attempt in range(TYPE_TRIES):
            board = await self.read()
            if len(board.history) != turn:
                return False
            if board.word(turn) == word:
                return True
            await self.clear(turn)
            if attempt and not board.word(turn):
                for _ in range(LETTERS):
                    await self.press("backspace")
            for ch in word:
                await self.press(ch)
                await asyncio.sleep(random.uniform(0.07, 0.18))
            await asyncio.sleep(0.35)
        board = await self.read()
        if len(board.history) != turn:
            return False
        if board.word(turn) in (word, ""):
            return True
        raise BoardLost(f"couldn't type {word} into her board")

    async def guess(self, word, turn):
        if not await self.type(word, turn):
            return "moved"
        for _ in range(2):
            before = (await self.read()).text
            await self.press("enter")
            start = time.monotonic()
            while time.monotonic() - start < FLIP_WAIT:
                await asyncio.sleep(POLL)
                board = await self.read()
                if board.pattern(turn) is not None:
                    return "played"
                flipping = any(s for _, s in board.rows[turn])
                if not flipping and len(HARD_MODE.findall(board.text)) > len(HARD_MODE.findall(before)):
                    return "hard mode"
                if not flipping and len(NOT_A_WORD.findall(board.text)) > len(NOT_A_WORD.findall(before)):
                    return "refused"
                if not flipping and time.monotonic() - start >= REFUSED_AFTER:
                    break
        return "refused"
